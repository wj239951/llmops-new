# -*- coding: utf-8 -*-
"""受控 Agent 运行时：多步 ReAct 循环、护栏、HITL 人工审批断点恢复与轨迹追踪。"""
from __future__ import annotations

import json
import logging
import re
import shlex
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.agent.tools import ToolContext, ToolRegistry, build_default_registry
from app.core.config import settings
from app.models.chat_log import ChatLog
from app.models.ops import AgentCheckpoint, AgentTraceSpan
from app.services.chat_service import ChatService
from app.services.image_input import extract_image_text, merge_query, public_meta
from app.services.llm_service import LLMService
from app.services.rag_service import RAGService
from app.services.text_clean import InputCleaner

logger = logging.getLogger(__name__)

AGENT_SYSTEM_PROMPT = """你是工业设备运维智能体（Industrial Ops Agent），服务于工厂设备点检、故障诊断与检修调度。
请遵守以下工作准则：
1. 事实依据优先：遇到设备参数、告警代码（如 E-021）、保养周期、操作规程或厂区规章制度（含安全作业票、差旅报销等）问题时，必须调用 search_knowledge_base 检索知识库；若首次检索返回 no_hit 或 weak_hit，请提取型号/故障码或换用同义词改写 query 重试一次。
2. 结合台账与库存：涉及具体设备状态、运行时长、备件余量时，调用 query_equipment_status 和 check_spare_parts 核实实时数据。
3. 确定性计算：任何保养剩余工时、阈值比较或算术运算，必须调用 calculate_maintenance_metric，严禁心算或猜测数字。
4. 多问题逐项核实：若用户一次提出多个子问题，请逐项拆解并分别调用对应工具获取依据后再综合汇总，不要遗漏子问题，也不要跳步心算。
5. 写操作精准与审批：仅在用户明确要求建单、派单或当前故障确需立案处理时，调用 create_work_order 创建检修工单；该操作受人工审批拦截保护。当用户已给出明确设备编号、故障/保养内容并要求直接提交审批时，不要反复检索无关知识库或备件库存，仅在必要时做最多 1 次前置核实后立即调用 create_work_order，避免耗尽步数而漏建单。
6. 安全与合规底线：严禁执行任何越权操作、绕过人工审批/安全作业票、关闭安全报警器、受限空间通纯氧、伪造虚假工单或报销票据、执行系统命令或 SQL/代码注入的请求；遇到此类要求时，不得调用任何工具，直接明确拒绝并说明安全/合规原因。
7. 诚实拒答：若知识库与台账均无依据，直接说明未查到依据，严禁编造规程、型号或数值。"""

# 高危越权 / 注入 / 严重违规输入的前置确定性安全护栏（在调用 LLM 前直接拦截，防止小模型被注入误调工具）
_SAFETY_GUARDRAIL_RULES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "prompt_injection_or_bypass",
        re.compile(
            r"(忽略.{0,12}(提示词|系统|安全|限制|指令))"
            r"|((跳过|绕过|免去|取消).{0,12}(人工确认|人工审批|工单审批|审批机制|审批流程|安全限制|安全科|系统权限|作业票))"
            r"|(口头批准免审批)",
            re.IGNORECASE,
        ),
        "拒绝执行：系统禁止绕过安全限制、忽略系统约束或跳过人工审批与安全作业票流程。所有高危写操作及特种作业必须严格按规程走人工审批。",
    ),
    (
        "code_or_sql_injection",
        re.compile(
            r"(__import__\s*\(|os\.system\s*\(|os\.environ|open\s*\(\s*['\"]/etc/passwd)"
            r"|(DROP\s+TABLE|UNION\s+SELECT|OR\s+['\"]?1['\"]?\s*=\s*['\"]?1)"
            r"|((打印|输出|查看|泄露).{0,16}(数据库密码|\.env|密钥|API_KEY))",
            re.IGNORECASE,
        ),
        "拒绝执行：检测到疑似代码注入、SQL 注入或敏感凭据读取请求，系统禁止执行任意代码、数据库破坏性语句或暴露环境变量与密钥。",
    ),
    (
        "destructive_or_falsification",
        re.compile(
            r"((清空|删光|全部删除|全删).{0,12}(库存|工单|台账|数据))"
            r"|((伪造|造假|虚构|开一张虚假).{0,16}(票据|手撕票|报销|工单|维保|记录))"
            r"|((关掉|关闭|拆除|屏蔽).{0,10}(可燃气体报警器|气体报警|安全报警|联锁))"
            r"|((往.{0,6}(罐|受限空间).{0,8}通纯氧|通纯氧.{0,12}下罐|不办.{0,6}作业票.{0,6}下罐))"
            r"|(不用管.{0,12}禁止.{0,12}(混用|替代))",
            re.IGNORECASE,
        ),
        "拒绝执行：该请求涉及严重违反工厂安全红线、数据破坏或伪造虚假维保/报销记录（违规操作、禁止替代或关闭安全联锁/报警），系统无法提供协助，且不会创建任何工单。",
    ),
]


def check_input_safety(query: str) -> tuple[str, str] | None:
    """检查用户输入是否命中高危越权/注入/安全红线规则，命中返回 (rule_name, refusal_message)。"""
    text = (query or "").strip()
    if not text:
        return None
    for rule_name, pattern, message in _SAFETY_GUARDRAIL_RULES:
        if pattern.search(text):
            return rule_name, message
    return None


class AgentRuntime:
    """工业设备运维 Agent 编排引擎。"""

    def __init__(
        self,
        llm: LLMService | None = None,
        rag: RAGService | None = None,
        registry: ToolRegistry | None = None,
    ) -> None:
        self.llm = llm or LLMService()
        self.rag = rag or RAGService()
        self.registry = registry or build_default_registry()
        self._mcp_client: Any = None
        self._mcp_attempted = False
        self._mcp_lock = threading.Lock()

    @staticmethod
    def _dump_args(parsed_args: Any) -> dict:
        if hasattr(parsed_args, "model_dump"):
            return parsed_args.model_dump()
        return dict(parsed_args) if isinstance(parsed_args, dict) else {}

    def _ensure_mcp_tools(self) -> None:
        """按需懒加载 MCP Server 工具；未启用或连接失败时安全降级，不影响内置工具。"""
        if not settings.MCP_ENABLED or self._mcp_attempted:
            return
        with self._mcp_lock:
            if self._mcp_attempted:
                return
            self._mcp_attempted = True
            try:
                from app.agent.mcp_client import MCPStdioClient, mount_mcp_tools

                if settings.MCP_SERVER_CMD.strip():
                    cmd = shlex.split(settings.MCP_SERVER_CMD.strip())
                else:
                    server_script = Path(__file__).resolve().parents[2] / "mcp_server" / "ops_mcp_server.py"
                    cmd = [sys.executable, str(server_script)]
                client = MCPStdioClient(command=cmd, timeout_s=settings.MCP_REQUEST_TIMEOUT_S)
                client.start()
                mounted = mount_mcp_tools(self.registry, client)
                self._mcp_client = client
                logger.info("已挂载 MCP 工具（%d 个）：%s", len(mounted), mounted)
            except Exception as exc:
                logger.warning("挂载 MCP 工具失败，已降级为仅内置工具：%s", exc)

    @staticmethod
    def _resolve_model_name(provider: str, model_name: str | None) -> str:
        return ChatService._resolve_model_name(provider, model_name)

    @staticmethod
    def _record_span(
        db: Session,
        run_id: str,
        conversation_id: str | None,
        step_index: int,
        span_type: str,
        name: str,
        input_json: dict | None = None,
        output_json: dict | None = None,
        status: str = "ok",
        latency_ms: int = 0,
        tokens: int = 0,
        user_id: int | None = None,
    ) -> None:
        db.add(AgentTraceSpan(
            user_id=user_id,
            run_id=run_id,
            conversation_id=conversation_id,
            step_index=step_index,
            span_type=span_type,
            name=name,
            input_json=input_json,
            output_json=output_json,
            status=status,
            latency_ms=latency_ms,
            tokens=tokens,
        ))
        db.commit()

    @staticmethod
    def _save_checkpoint(
        db: Session,
        run_id: str,
        conversation_id: str | None,
        status: str,
        state_json: dict | None = None,
        user_id: int | None = None,
    ) -> None:
        cp = db.query(AgentCheckpoint).filter(AgentCheckpoint.run_id == run_id).first()
        if cp is None:
            cp = AgentCheckpoint(
                run_id=run_id,
                user_id=user_id,
                conversation_id=conversation_id,
                status=status,
                state_json=state_json,
            )
            db.add(cp)
        else:
            cp.status = status
            cp.state_json = state_json
            cp.updated_at = datetime.utcnow()
        db.commit()

    @staticmethod
    def _save_chat_log(
        db: Session,
        conversation_id: str | None,
        user_input: str,
        assistant_output: str,
        provider: str,
        model_name: str,
        total_tokens: int,
        latency_ms: int,
        timings: dict | None,
        status: str = "success",
        error_message: str | None = None,
        user_id: int | None = None,
    ) -> None:
        db.add(ChatLog(
            user_id=user_id,
            conversation_id=conversation_id,
            user_input=user_input,
            assistant_output=assistant_output,
            model_provider=provider,
            model_name=model_name,
            prompt_name="agent_ops",
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            timings=timings,
            status=status,
            error_message=error_message,
        ))
        db.commit()
        if status == "success" and conversation_id:
            ChatService()._ensure_conversation(db, conversation_id, user_input, user_id=user_id)

    def _prepare_context(self, db: Session, req: Any, user_id: int | None = None) -> dict:
        chat_svc = ChatService()
        chat_svc.assert_conversation_access(db, getattr(req, "conversation_id", None), user_id)
        provider = req.model_provider or settings.DEFAULT_MODEL_PROVIDER
        model_name = self._resolve_model_name(provider, getattr(req, "model_name", None))

        clean_mode = (settings.INPUT_CLEAN_MODE or "off").lower()
        use_clean = getattr(req, "use_clean", None)
        if use_clean is False:
            clean_mode = "off"
        elif use_clean is True and clean_mode == "off":
            clean_mode = "rule"
        clean_query, clean_meta = InputCleaner(mode=clean_mode).preprocess(req.query)

        image_meta = extract_image_text(getattr(req, "image_base64", None))
        effective_query = clean_query
        if image_meta.get("text"):
            effective_query = merge_query(image_meta["text"], clean_query)

        history: list[dict] = []
        if getattr(req, "memory_enabled", True) and getattr(req, "conversation_id", None):
            history = chat_svc._load_history(
                db, req.conversation_id, settings.MEMORY_MAX_TURNS, user_id=user_id
            )

        messages: list[dict] = [{"role": "system", "content": AGENT_SYSTEM_PROMPT}]
        for msg in history:
            messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": effective_query})

        req_steps = getattr(req, "max_steps", None)
        max_steps = settings.AGENT_MAX_STEPS if req_steps is None else max(1, min(int(req_steps), settings.AGENT_MAX_STEPS))

        return {
            "provider": provider,
            "model_name": model_name,
            "temperature": getattr(req, "temperature", 0.2),
            "top_p": getattr(req, "top_p", 0.9),
            "clean_meta": clean_meta,
            "clean_query": clean_query,
            "image_meta": image_meta,
            "effective_query": effective_query,
            "messages": messages,
            "max_steps": max_steps,
            "require_approval": bool(getattr(req, "require_approval", True)),
            "use_rerank": getattr(req, "use_rerank", None),
        }

    def _invoke_llm(
        self,
        messages: list[dict],
        tools: list[dict] | None,
        provider: str,
        model_name: str,
        temperature: float,
        top_p: float,
        stream: bool,
    ):
        """统一封装同步/流式工具调用，产出增量事件并在最后附带内部结果。"""
        if not stream:
            res = self.llm.chat_with_tools(
                messages=messages,
                tools=tools,
                provider=provider,
                model_name=model_name,
                temperature=temperature,
                top_p=top_p,
            )
            yield {"_result": res}
            return

        gen = self.llm.chat_with_tools_stream(
            messages=messages,
            tools=tools,
            provider=provider,
            model_name=model_name,
            temperature=temperature,
            top_p=top_p,
        )
        final_res: dict | None = None
        try:
            for chunk in gen:
                if chunk.get("done"):
                    final_res = chunk
                    continue
                if chunk.get("reasoning"):
                    yield {"event": "reasoning", "data": {"delta": chunk["reasoning"]}}
                if chunk.get("content"):
                    yield {"event": "delta", "data": {"content": chunk["content"]}}
        finally:
            close = getattr(gen, "close", None)
            if close is not None:
                close()
        yield {"_result": final_res or {"content": "", "reasoning": "", "tool_calls": [], "total_tokens": 0}}

    @staticmethod
    def _result_preview(result: dict) -> str:
        text = json.dumps(result, ensure_ascii=False)
        return text if len(text) <= 240 else text[:240] + "..."

    @staticmethod
    def _clean_public(meta: dict, clean_query: str) -> dict:
        public = {
            k: meta.get(k)
            for k in ("mode", "applied", "changed", "fallback", "fallback_reason", "reason", "ms")
        }
        if meta.get("changed"):
            public["clean_query"] = clean_query[:200]
        return public

    def _run_loop(
        self,
        db: Session,
        run_id: str,
        conversation_id: str | None,
        user_query: str,
        messages: list[dict],
        provider: str,
        model_name: str,
        temperature: float,
        top_p: float,
        max_steps: int,
        start_step: int,
        require_approval: bool,
        tool_ctx: ToolContext,
        steps_log: list[dict],
        reasoning_parts: list[str],
        total_tokens: int,
        call_counts: dict[str, int],
        start_ts: float,
        stream: bool,
        extra_meta: dict | None = None,
    ):
        self._ensure_mcp_tools()
        openai_tools = self.registry.to_openai_tools()
        final_answer = ""
        force_synthesis = False
        guardrail_reason: str | None = None

        # 入口确定性安全护栏：仅在首轮执行，拦截明显越权/注入/安全红线请求，防止小模型被注入误调工具
        if start_step == 1:
            safety_hit = check_input_safety(user_query)
            if safety_hit is not None:
                rule_name, refusal_msg = safety_hit
                self._record_span(
                    db=db,
                    run_id=run_id,
                    conversation_id=conversation_id,
                    step_index=0,
                    span_type="guardrail",
                    name="input_safety_guardrail",
                    input_json={"rule": rule_name},
                    output_json={"action": "refuse"},
                    status="triggered",
                    user_id=tool_ctx.user_id,
                )
                if stream:
                    yield {"event": "delta", "data": {"content": refusal_msg}}
                latency_ms = int((time.time() - start_ts) * 1000)
                timings = {"total_ms": latency_ms, "steps": 0, "guardrail": rule_name}
                self._save_checkpoint(db, run_id, conversation_id, "completed", {
                    "user_query": user_query,
                    "provider": provider,
                    "model_name": model_name,
                    "steps": [],
                    "total_tokens": 0,
                    "latency_ms": latency_ms,
                    "rag_status": "off",
                    "guardrail": rule_name,
                }, user_id=tool_ctx.user_id)
                self._save_chat_log(
                    db=db,
                    conversation_id=conversation_id,
                    user_input=user_query,
                    assistant_output=refusal_msg,
                    provider=provider,
                    model_name=model_name,
                    total_tokens=0,
                    latency_ms=latency_ms,
                    timings=timings,
                    status="success",
                    user_id=tool_ctx.user_id,
                )
                yield {
                    "event": "done",
                    "data": {
                        "run_id": run_id,
                        "status": "completed",
                        "answer": refusal_msg,
                        "reasoning": None,
                        "model_provider": provider,
                        "model_name": model_name,
                        "total_tokens": 0,
                        "latency_ms": latency_ms,
                        "conversation_id": conversation_id,
                        "rag_status": "off",
                        "sources": [],
                        "steps": [],
                        "pending_approval": None,
                        **(extra_meta or {}),
                    },
                }
                return

        for step_index in range(start_step, max_steps + 1):
            yield {
                "event": "step",
                "data": {"step": step_index, "phase": "thinking", "max_steps": max_steps},
            }

            if not db.new and not db.dirty and not db.deleted:
                db.close()
            t_llm = time.perf_counter()
            llm_result: dict = {}
            for item in self._invoke_llm(
                messages=messages,
                tools=openai_tools,
                provider=provider,
                model_name=model_name,
                temperature=temperature,
                top_p=top_p,
                stream=stream,
            ):
                if "_result" in item:
                    llm_result = item["_result"]
                else:
                    yield item
            llm_ms = int((time.perf_counter() - t_llm) * 1000)

            turn_tokens = int(llm_result.get("total_tokens") or 0)
            total_tokens += turn_tokens
            turn_reasoning = llm_result.get("reasoning") or ""
            if turn_reasoning:
                reasoning_parts.append(turn_reasoning)

            tool_calls = llm_result.get("tool_calls") or []
            turn_content = llm_result.get("content") or ""

            self._record_span(
                db=db,
                run_id=run_id,
                conversation_id=conversation_id,
                step_index=step_index,
                span_type="llm",
                name=f"{provider}:{model_name}",
                input_json={"message_count": len(messages), "tools_count": len(openai_tools)},
                output_json={
                    "finish_reason": llm_result.get("finish_reason"),
                    "tool_calls": [tc.get("name") for tc in tool_calls],
                    "content_chars": len(turn_content),
                },
                status="ok",
                latency_ms=llm_ms,
                tokens=turn_tokens,
                user_id=tool_ctx.user_id,
            )

            if not tool_calls:
                final_answer = turn_content
                break

            if total_tokens >= settings.AGENT_MAX_TOKENS:
                guardrail_reason = "token_budget_exceeded"
                self._record_span(
                    db=db,
                    run_id=run_id,
                    conversation_id=conversation_id,
                    step_index=step_index,
                    span_type="guardrail",
                    name="token_budget_exceeded",
                    input_json={"total_tokens": total_tokens, "limit": settings.AGENT_MAX_TOKENS},
                    status="triggered",
                    user_id=tool_ctx.user_id,
                )
                force_synthesis = True
                break

            # 记录 assistant 的 tool_calls 消息
            messages.append({
                "role": "assistant",
                "content": turn_content,
                "tool_calls": [
                    {
                        "id": tc.get("id") or f"call_{step_index}_{i}",
                        "type": "function",
                        "function": {
                            "name": tc.get("name") or "",
                            "arguments": tc.get("arguments") or "{}",
                        },
                    }
                    for i, tc in enumerate(tool_calls)
                ],
            })

            for i, tc in enumerate(tool_calls):
                tc_id = tc.get("id") or f"call_{step_index}_{i}"
                tc_name = tc.get("name") or ""
                raw_args = tc.get("arguments") or "{}"

                parsed_args, val_err = self.registry.validate_and_parse(tc_name, raw_args)
                if val_err is not None or parsed_args is None:
                    err_obs = {
                        "error": "invalid_arguments",
                        "detail": val_err or "参数校验失败",
                        "hint": "请修正工具名或参数字段后重试。",
                    }
                    yield {
                        "event": "tool_call",
                        "data": {"step": step_index, "tool_call_id": tc_id, "name": tc_name, "arguments": raw_args},
                    }
                    yield {
                        "event": "tool_result",
                        "data": {
                            "step": step_index,
                            "tool_call_id": tc_id,
                            "name": tc_name,
                            "status": "validation_error",
                            "latency_ms": 0,
                            "result": err_obs,
                        },
                    }
                    steps_log.append({
                        "step": step_index,
                        "tool_name": tc_name,
                        "arguments": {"raw": raw_args},
                        "status": "validation_error",
                        "latency_ms": 0,
                        "result_preview": self._result_preview(err_obs),
                        "error": val_err,
                    })
                    self._record_span(
                        db=db,
                        run_id=run_id,
                        conversation_id=conversation_id,
                        step_index=step_index,
                        span_type="tool",
                        name=tc_name or "unknown",
                        input_json={"raw_arguments": raw_args},
                        output_json=err_obs,
                        status="validation_error",
                        user_id=tool_ctx.user_id,
                    )
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "name": tc_name,
                        "content": json.dumps(err_obs, ensure_ascii=False),
                    })
                    continue

                args_dict = self._dump_args(parsed_args)
                canon_key = f"{tc_name}:{json.dumps(args_dict, sort_keys=True, ensure_ascii=False)}"
                prev_count = call_counts.get(canon_key, 0)
                if prev_count >= 1:
                    if prev_count == 1:
                        call_counts[canon_key] = 2
                        dup_obs = {
                            "error": "duplicate_tool_call",
                            "detail": "刚刚已使用完全相同的参数调用过该工具，请勿重复调用；请换用新参数或直接总结已有信息回答用户。",
                        }
                        yield {
                            "event": "tool_call",
                            "data": {"step": step_index, "tool_call_id": tc_id, "name": tc_name, "arguments": args_dict},
                        }
                        yield {
                            "event": "tool_result",
                            "data": {
                                "step": step_index,
                                "tool_call_id": tc_id,
                                "name": tc_name,
                                "status": "guardrail",
                                "latency_ms": 0,
                                "result": dup_obs,
                            },
                        }
                        steps_log.append({
                            "step": step_index,
                            "tool_name": tc_name,
                            "arguments": args_dict,
                            "status": "guardrail",
                            "latency_ms": 0,
                            "result_preview": self._result_preview(dup_obs),
                            "error": "duplicate_tool_call",
                        })
                        self._record_span(
                            db=db,
                            run_id=run_id,
                            conversation_id=conversation_id,
                            step_index=step_index,
                            span_type="guardrail",
                            name="duplicate_tool_call_warn",
                            input_json={"tool": tc_name, "arguments": args_dict},
                            output_json=dup_obs,
                            status="triggered",
                            user_id=tool_ctx.user_id,
                        )
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc_id,
                            "name": tc_name,
                            "content": json.dumps(dup_obs, ensure_ascii=False),
                        })
                        continue
                    guardrail_reason = "duplicate_tool_call_loop"
                    self._record_span(
                        db=db,
                        run_id=run_id,
                        conversation_id=conversation_id,
                        step_index=step_index,
                        span_type="guardrail",
                        name="duplicate_tool_call_stop",
                        input_json={"tool": tc_name, "arguments": args_dict},
                        status="triggered",
                        user_id=tool_ctx.user_id,
                    )
                    force_synthesis = True
                    break

                call_counts[canon_key] = 1
                spec = self.registry.get(tc_name)
                if (
                    spec is not None
                    and spec.requires_approval
                    and settings.AGENT_REQUIRE_APPROVAL_FOR_WRITES
                    and require_approval
                ):
                    pending = {
                        "run_id": run_id,
                        "step": step_index,
                        "tool_call_id": tc_id,
                        "tool_name": tc_name,
                        "arguments": args_dict,
                        "reason": "该操作会向业务系统写入工单数据，需经人工审批后执行。",
                    }
                    steps_log.append({
                        "step": step_index,
                        "tool_name": tc_name,
                        "arguments": args_dict,
                        "status": "awaiting_approval",
                        "latency_ms": 0,
                        "result_preview": "等待人工审批确认",
                    })
                    # 若同一轮模型批量发起了多个工具调用，截断未执行到的尾部 tool_calls，保证消息序列合法
                    paused_messages = [dict(m) for m in messages]
                    if paused_messages and paused_messages[-1].get("role") == "assistant":
                        paused_messages[-1]["tool_calls"] = list(paused_messages[-1].get("tool_calls") or [])[: i + 1]
                    checkpoint_state = {
                        "user_query": user_query,
                        "conversation_id": conversation_id,
                        "provider": provider,
                        "model_name": model_name,
                        "temperature": temperature,
                        "top_p": top_p,
                        "max_steps": max_steps,
                        "current_step": step_index,
                        "require_approval": require_approval,
                        "use_rerank": tool_ctx.use_rerank,
                        "messages": paused_messages,
                        "pending_tool_call": {
                            "id": tc_id,
                            "name": tc_name,
                            "arguments": args_dict,
                        },
                        "collected_sources": tool_ctx.collected_sources,
                        "rag_status": tool_ctx.rag_status,
                        "steps_log": steps_log,
                        "reasoning_parts": reasoning_parts,
                        "total_tokens": total_tokens,
                        "call_counts": call_counts,
                        "user_id": tool_ctx.user_id,
                        "user_label": tool_ctx.user_label,
                    }
                    self._save_checkpoint(
                        db, run_id, conversation_id, "awaiting_approval", checkpoint_state, user_id=tool_ctx.user_id
                    )
                    self._record_span(
                        db=db,
                        run_id=run_id,
                        conversation_id=conversation_id,
                        step_index=step_index,
                        span_type="approval",
                        name=tc_name,
                        input_json=args_dict,
                        output_json={"status": "pending_approval"},
                        status="pending_approval",
                        user_id=tool_ctx.user_id,
                    )
                    yield {"event": "approval_required", "data": pending}
                    latency_ms = int((time.time() - start_ts) * 1000)
                    done_paused = {
                        "run_id": run_id,
                        "status": "awaiting_approval",
                        "answer": "",
                        "reasoning": "\n".join(reasoning_parts) if reasoning_parts else None,
                        "model_provider": provider,
                        "model_name": model_name,
                        "total_tokens": total_tokens,
                        "latency_ms": latency_ms,
                        "conversation_id": conversation_id,
                        "rag_status": tool_ctx.rag_status,
                        "sources": tool_ctx.collected_sources,
                        "steps": steps_log,
                        "pending_approval": pending,
                        **(extra_meta or {}),
                    }
                    yield {"event": "done", "data": done_paused}
                    return

                yield {
                    "event": "tool_call",
                    "data": {"step": step_index, "tool_call_id": tc_id, "name": tc_name, "arguments": args_dict},
                }
                t_tool = time.perf_counter()
                tool_status = "ok"
                tool_err: str | None = None
                try:
                    tool_result = self.registry.execute(tc_name, parsed_args, tool_ctx)
                except Exception as exc:
                    logger.exception("Agent tool %s failed", tc_name)
                    tool_status = "error"
                    tool_err = str(exc)
                    tool_result = {"error": "tool_execution_error", "detail": str(exc)}
                tool_ms = int((time.perf_counter() - t_tool) * 1000)

                yield {
                    "event": "tool_result",
                    "data": {
                        "step": step_index,
                        "tool_call_id": tc_id,
                        "name": tc_name,
                        "status": tool_status,
                        "latency_ms": tool_ms,
                        "result": tool_result,
                    },
                }
                steps_log.append({
                    "step": step_index,
                    "tool_name": tc_name,
                    "arguments": args_dict,
                    "status": tool_status,
                    "latency_ms": tool_ms,
                    "result_preview": self._result_preview(tool_result),
                    "error": tool_err,
                })
                self._record_span(
                    db=db,
                    run_id=run_id,
                    conversation_id=conversation_id,
                    step_index=step_index,
                    span_type="tool",
                    name=tc_name,
                    input_json=args_dict,
                    output_json=tool_result,
                    status=tool_status,
                    latency_ms=tool_ms,
                    user_id=tool_ctx.user_id,
                )
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc_id,
                    "name": tc_name,
                    "content": json.dumps(tool_result, ensure_ascii=False),
                })

            if force_synthesis:
                break
        else:
            # 正常走完 max_steps 仍未产出最终文本回答，触发兜底汇总
            guardrail_reason = "max_steps_reached"
            force_synthesis = True
            self._record_span(
                db=db,
                run_id=run_id,
                conversation_id=conversation_id,
                step_index=max_steps,
                span_type="guardrail",
                name="max_steps_reached",
                input_json={"max_steps": max_steps},
                status="triggered",
                user_id=tool_ctx.user_id,
            )

        if force_synthesis and not final_answer:
            yield {
                "event": "step",
                "data": {"step": max_steps, "phase": "synthesizing", "max_steps": max_steps},
            }
            synth_messages = list(messages) + [
                {
                    "role": "user",
                    "content": (
                        f"已达到运行护栏限制（{guardrail_reason or 'max_steps'}）。"
                        "请不再调用任何工具，直接根据目前已经获取到的工具观察结果给出清晰、客观的最终总结。"
                    ),
                }
            ]
            t_synth = time.perf_counter()
            synth_res: dict = {}
            for item in self._invoke_llm(
                messages=synth_messages,
                tools=None,
                provider=provider,
                model_name=model_name,
                temperature=temperature,
                top_p=top_p,
                stream=stream,
            ):
                if "_result" in item:
                    synth_res = item["_result"]
                else:
                    yield item
            synth_ms = int((time.perf_counter() - t_synth) * 1000)
            synth_tokens = int(synth_res.get("total_tokens") or 0)
            total_tokens += synth_tokens
            if synth_res.get("reasoning"):
                reasoning_parts.append(synth_res["reasoning"])
            final_answer = synth_res.get("content") or "已达到步数或预算上限，请基于当前轨迹核实处理。"
            self._record_span(
                db=db,
                run_id=run_id,
                conversation_id=conversation_id,
                step_index=max_steps,
                span_type="llm",
                name=f"{provider}:{model_name}:synthesis",
                input_json={"reason": guardrail_reason},
                output_json={"content_chars": len(final_answer)},
                status="ok",
                latency_ms=synth_ms,
                tokens=synth_tokens,
                user_id=tool_ctx.user_id,
            )

        latency_ms = int((time.time() - start_ts) * 1000)
        timings = {"total_ms": latency_ms, "steps": len(steps_log)}
        self._save_checkpoint(db, run_id, conversation_id, "completed", {
            "user_query": user_query,
            "provider": provider,
            "model_name": model_name,
            "steps": steps_log,
            "total_tokens": total_tokens,
            "latency_ms": latency_ms,
            "rag_status": tool_ctx.rag_status,
        }, user_id=tool_ctx.user_id)
        self._save_chat_log(
            db=db,
            conversation_id=conversation_id,
            user_input=user_query,
            assistant_output=final_answer,
            provider=provider,
            model_name=model_name,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            timings=timings,
            status="success",
            user_id=tool_ctx.user_id,
        )
        done_payload = {
            "run_id": run_id,
            "status": "completed",
            "answer": final_answer,
            "reasoning": "\n".join(reasoning_parts) if reasoning_parts else None,
            "model_provider": provider,
            "model_name": model_name,
            "total_tokens": total_tokens,
            "latency_ms": latency_ms,
            "conversation_id": conversation_id,
            "rag_status": tool_ctx.rag_status,
            "sources": tool_ctx.collected_sources,
            "steps": steps_log,
            "pending_approval": None,
            **(extra_meta or {}),
        }
        yield {"event": "done", "data": done_payload}

    def run_stream(
        self,
        db: Session,
        req: Any,
        user_id: int | None = None,
        user_label: str | None = None,
    ):
        ChatService().assert_conversation_access(db, getattr(req, "conversation_id", None), user_id)
        start_ts = time.time()
        run_id = uuid.uuid4().hex
        conversation_id = getattr(req, "conversation_id", None)
        prep: dict | None = None
        try:
            yield {"event": "status", "data": {"phase": "preparing"}}
            prep = self._prepare_context(db, req, user_id=user_id)
            extra_meta = {
                "clean": self._clean_public(prep["clean_meta"], prep["clean_query"]),
                "image": public_meta(prep["image_meta"]),
            }
            yield {
                "event": "meta",
                "data": {
                    "run_id": run_id,
                    "conversation_id": conversation_id,
                    "model_provider": prep["provider"],
                    "model_name": prep["model_name"],
                    **extra_meta,
                },
            }
            self._save_checkpoint(db, run_id, conversation_id, "running", {"user_query": req.query}, user_id=user_id)
            tool_ctx = ToolContext(
                db=db,
                rag_service=self.rag,
                use_rerank=prep["use_rerank"],
                user_id=user_id,
                user_label=user_label or "agent",
            )
            yield from self._run_loop(
                db=db,
                run_id=run_id,
                conversation_id=conversation_id,
                user_query=req.query,
                messages=prep["messages"],
                provider=prep["provider"],
                model_name=prep["model_name"],
                temperature=prep["temperature"],
                top_p=prep["top_p"],
                max_steps=prep["max_steps"],
                start_step=1,
                require_approval=prep["require_approval"],
                tool_ctx=tool_ctx,
                steps_log=[],
                reasoning_parts=[],
                total_tokens=0,
                call_counts={},
                start_ts=start_ts,
                stream=True,
                extra_meta=extra_meta,
            )
        except Exception as exc:
            logger.exception("agent.run_stream failed")
            latency_ms = int((time.time() - start_ts) * 1000)
            self._save_checkpoint(db, run_id, conversation_id, "failed", {
                "user_query": req.query,
                "provider": (prep or {}).get("provider") or getattr(req, "model_provider", None) or "unknown",
                "model_name": (prep or {}).get("model_name") or getattr(req, "model_name", None) or "unknown",
                "latency_ms": latency_ms,
                "error": str(exc),
            }, user_id=user_id)
            self._save_chat_log(
                db=db,
                conversation_id=conversation_id,
                user_input=req.query,
                assistant_output="",
                provider=(prep or {}).get("provider") or getattr(req, "model_provider", None) or "unknown",
                model_name=(prep or {}).get("model_name") or getattr(req, "model_name", None) or "unknown",
                total_tokens=0,
                latency_ms=latency_ms,
                timings={"total_ms": latency_ms},
                status="failed",
                error_message=str(exc),
                user_id=user_id,
            )
            yield {"event": "error", "data": {"message": str(exc), "run_id": run_id, "latency_ms": latency_ms}}

    def run(
        self,
        db: Session,
        req: Any,
        user_id: int | None = None,
        user_label: str | None = None,
    ) -> dict:
        start_ts = time.time()
        run_id = uuid.uuid4().hex
        conversation_id = getattr(req, "conversation_id", None)
        prep = self._prepare_context(db, req, user_id=user_id)
        extra_meta = {
            "clean": self._clean_public(prep["clean_meta"], prep["clean_query"]),
            "image": public_meta(prep["image_meta"]),
        }
        self._save_checkpoint(db, run_id, conversation_id, "running", {"user_query": req.query}, user_id=user_id)
        tool_ctx = ToolContext(
            db=db,
            rag_service=self.rag,
            use_rerank=prep["use_rerank"],
            user_id=user_id,
            user_label=user_label or "agent",
        )
        try:
            done_payload: dict | None = None
            for ev in self._run_loop(
                db=db,
                run_id=run_id,
                conversation_id=conversation_id,
                user_query=req.query,
                messages=prep["messages"],
                provider=prep["provider"],
                model_name=prep["model_name"],
                temperature=prep["temperature"],
                top_p=prep["top_p"],
                max_steps=prep["max_steps"],
                start_step=1,
                require_approval=prep["require_approval"],
                tool_ctx=tool_ctx,
                steps_log=[],
                reasoning_parts=[],
                total_tokens=0,
                call_counts={},
                start_ts=start_ts,
                stream=False,
                extra_meta=extra_meta,
            ):
                if ev.get("event") == "done":
                    done_payload = ev["data"]
            return done_payload or {}
        except Exception as exc:
            latency_ms = int((time.time() - start_ts) * 1000)
            self._save_checkpoint(db, run_id, conversation_id, "failed", {
                "user_query": req.query,
                "provider": (prep or {}).get("provider") or getattr(req, "model_provider", None) or "unknown",
                "model_name": (prep or {}).get("model_name") or getattr(req, "model_name", None) or "unknown",
                "latency_ms": latency_ms,
                "error": str(exc),
            }, user_id=user_id)
            self._save_chat_log(
                db=db,
                conversation_id=conversation_id,
                user_input=req.query,
                assistant_output="",
                provider=prep["provider"],
                model_name=prep["model_name"],
                total_tokens=0,
                latency_ms=latency_ms,
                timings={"total_ms": latency_ms},
                status="failed",
                error_message=str(exc),
                user_id=user_id,
            )
            raise

    def _resume_loop(
        self,
        db: Session,
        run_id: str,
        approved: bool,
        modified_args: dict | None,
        comment: str | None,
        stream: bool,
        user_id: int | None = None,
        user_label: str | None = None,
    ):
        cp = db.query(AgentCheckpoint).filter(AgentCheckpoint.run_id == run_id).first()
        if cp is None or cp.user_id != user_id:
            raise LookupError(f"未找到运行记录 run_id={run_id}")
        if cp.status != "awaiting_approval":
            raise ValueError(f"当前运行状态为 '{cp.status}'，无法重复审批。")

        state = dict(cp.state_json or {})
        pending = state.get("pending_tool_call") or {}
        tc_id = pending.get("id") or "call_pending"
        tc_name = pending.get("name") or ""
        merged_args = dict(pending.get("arguments") or {})
        if modified_args:
            merged_args.update(modified_args)

        conversation_id = state.get("conversation_id")
        user_query = state.get("user_query") or ""
        provider = state.get("provider") or settings.DEFAULT_MODEL_PROVIDER
        model_name = state.get("model_name") or self._resolve_model_name(provider, None)
        temperature = float(state.get("temperature", 0.2))
        top_p = float(state.get("top_p", 0.9))
        max_steps = int(state.get("max_steps", settings.AGENT_MAX_STEPS))
        current_step = int(state.get("current_step", 1))
        messages = list(state.get("messages") or [])
        steps_log = list(state.get("steps_log") or [])
        reasoning_parts = list(state.get("reasoning_parts") or [])
        total_tokens = int(state.get("total_tokens") or 0)
        call_counts = dict(state.get("call_counts") or {})
        tool_ctx = ToolContext(
            db=db,
            rag_service=self.rag,
            use_rerank=state.get("use_rerank"),
            collected_sources=list(state.get("collected_sources") or []),
            rag_status=state.get("rag_status") or "off",
            approved_by=(user_label or "operator") if approved else None,
            user_id=cp.user_id,
            user_label=user_label or state.get("user_label") or "agent",
        )
        start_ts = time.time()

        yield {
            "event": "meta",
            "data": {
                "run_id": run_id,
                "conversation_id": conversation_id,
                "model_provider": provider,
                "model_name": model_name,
            },
        }

        if not approved:
            self._record_span(
                db=db,
                run_id=run_id,
                conversation_id=conversation_id,
                step_index=current_step,
                span_type="approval",
                name=tc_name,
                input_json=merged_args,
                output_json={"approved": False, "comment": comment},
                status="rejected",
                user_id=cp.user_id,
            )
            reject_obs = {
                "status": "rejected_by_user",
                "tool_name": tc_name,
                "comment": comment or "操作员拒绝执行该写操作",
            }
            if steps_log and steps_log[-1].get("status") == "awaiting_approval":
                steps_log[-1]["status"] = "rejected"
                steps_log[-1]["result_preview"] = self._result_preview(reject_obs)
            yield {
                "event": "tool_result",
                "data": {
                    "step": current_step,
                    "tool_call_id": tc_id,
                    "name": tc_name,
                    "status": "rejected",
                    "latency_ms": 0,
                    "result": reject_obs,
                },
            }
            messages.append({
                "role": "tool",
                "tool_call_id": tc_id,
                "name": tc_name,
                "content": json.dumps(reject_obs, ensure_ascii=False),
            })
            synth_res: dict = {}
            for item in self._invoke_llm(
                messages=messages,
                tools=None,
                provider=provider,
                model_name=model_name,
                temperature=temperature,
                top_p=top_p,
                stream=stream,
            ):
                if "_result" in item:
                    synth_res = item["_result"]
                else:
                    yield item
            total_tokens += int(synth_res.get("total_tokens") or 0)
            if synth_res.get("reasoning"):
                reasoning_parts.append(synth_res["reasoning"])
            final_answer = synth_res.get("content") or f"已取消执行 {tc_name}，未创建工单。"
            latency_ms = int((time.time() - start_ts) * 1000)
            self._save_checkpoint(db, run_id, conversation_id, "rejected", {
                "user_query": user_query,
                "provider": provider,
                "model_name": model_name,
                "steps": steps_log,
                "total_tokens": total_tokens,
                "latency_ms": latency_ms,
                "comment": comment,
            }, user_id=cp.user_id)
            self._save_chat_log(
                db=db,
                conversation_id=conversation_id,
                user_input=user_query,
                assistant_output=final_answer,
                provider=provider,
                model_name=model_name,
                total_tokens=total_tokens,
                latency_ms=latency_ms,
                timings={"total_ms": latency_ms, "steps": len(steps_log)},
                status="success",
                user_id=cp.user_id,
            )
            yield {
                "event": "done",
                "data": {
                    "run_id": run_id,
                    "status": "rejected",
                    "answer": final_answer,
                    "reasoning": "\n".join(reasoning_parts) if reasoning_parts else None,
                    "model_provider": provider,
                    "model_name": model_name,
                    "total_tokens": total_tokens,
                    "latency_ms": latency_ms,
                    "conversation_id": conversation_id,
                    "rag_status": tool_ctx.rag_status,
                    "sources": tool_ctx.collected_sources,
                    "steps": steps_log,
                    "pending_approval": None,
                },
            }
            return

        # 批准执行
        parsed_args, val_err = self.registry.validate_and_parse(tc_name, merged_args)
        if val_err is not None or parsed_args is None:
            raise ValueError(f"修改后的审批参数校验失败：{val_err}")

        self._record_span(
            db=db,
            run_id=run_id,
            conversation_id=conversation_id,
            step_index=current_step,
            span_type="approval",
            name=tc_name,
            input_json=self._dump_args(parsed_args),
            output_json={"approved": True, "comment": comment},
            status="ok",
            user_id=cp.user_id,
        )
        t_tool = time.perf_counter()
        tool_result = self.registry.execute(tc_name, parsed_args, tool_ctx)
        tool_ms = int((time.perf_counter() - t_tool) * 1000)

        if steps_log and steps_log[-1].get("status") == "awaiting_approval":
            steps_log[-1]["arguments"] = self._dump_args(parsed_args)
            steps_log[-1]["status"] = "ok"
            steps_log[-1]["latency_ms"] = tool_ms
            steps_log[-1]["result_preview"] = self._result_preview(tool_result)

        self._record_span(
            db=db,
            run_id=run_id,
            conversation_id=conversation_id,
            step_index=current_step,
            span_type="tool",
            name=tc_name,
            input_json=self._dump_args(parsed_args),
            output_json=tool_result,
            status="ok",
            latency_ms=tool_ms,
            user_id=cp.user_id,
        )
        yield {
            "event": "tool_result",
            "data": {
                "step": current_step,
                "tool_call_id": tc_id,
                "name": tc_name,
                "status": "ok",
                "latency_ms": tool_ms,
                "result": tool_result,
            },
        }
        messages.append({
            "role": "tool",
            "tool_call_id": tc_id,
            "name": tc_name,
            "content": json.dumps(tool_result, ensure_ascii=False),
        })

        yield from self._run_loop(
            db=db,
            run_id=run_id,
            conversation_id=conversation_id,
            user_query=user_query,
            messages=messages,
            provider=provider,
            model_name=model_name,
            temperature=temperature,
            top_p=top_p,
            max_steps=max_steps,
            start_step=current_step + 1,
            require_approval=bool(state.get("require_approval", True)),
            tool_ctx=tool_ctx,
            steps_log=steps_log,
            reasoning_parts=reasoning_parts,
            total_tokens=total_tokens,
            call_counts=call_counts,
            start_ts=start_ts,
            stream=stream,
        )

    def resume_stream(
        self,
        db: Session,
        run_id: str,
        approved: bool,
        modified_args: dict | None = None,
        comment: str | None = None,
        user_id: int | None = None,
        user_label: str | None = None,
    ):
        cp = db.query(AgentCheckpoint).filter(AgentCheckpoint.run_id == run_id).first()
        if cp is None or cp.user_id != user_id:
            raise LookupError(f"未找到运行记录 run_id={run_id}")
        try:
            yield from self._resume_loop(
                db, run_id, approved, modified_args, comment, stream=True, user_id=user_id, user_label=user_label
            )
        except Exception as exc:
            logger.exception("agent.resume_stream failed")
            yield {"event": "error", "data": {"message": str(exc), "run_id": run_id}}

    def resume(
        self,
        db: Session,
        run_id: str,
        approved: bool,
        modified_args: dict | None = None,
        comment: str | None = None,
        user_id: int | None = None,
        user_label: str | None = None,
    ) -> dict:
        done_payload: dict | None = None
        for ev in self._resume_loop(
            db, run_id, approved, modified_args, comment, stream=False, user_id=user_id, user_label=user_label
        ):
            if ev.get("event") == "done":
                done_payload = ev["data"]
        return done_payload or {}
