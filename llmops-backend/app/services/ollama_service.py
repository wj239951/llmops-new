# 调用本地 Ollama 接口，访问本地对话/工具模型（默认 qwen3:4b）。
import json
import re

import requests
from app.core.config import settings

class OllamaService:
    @staticmethod
    def _build_options(temperature: float, top_p: float) -> dict:
        opts: dict = {"temperature": temperature, "top_p": top_p}
        if settings.OLLAMA_NUM_CTX > 0:
            opts["num_ctx"] = settings.OLLAMA_NUM_CTX
        return opts

    def _build_prompt(
        self,
        query: str,
        system_prompt: str,
        history: list[dict] | None = None,
    ) -> str:
        # 会话记忆：把最近若干轮历史拼成文本块，和系统提示词一起塞进 prompt。
        history_block = ""
        if history:
            lines = []
            for msg in history:  # 遍历对话历史
                role = "用户" if msg.get("role") == "user" else "助手"  # 确定模板
                content = (msg.get("content") or "").strip()  # 删除空格
                if content:  # 删除掉空格后没有内容的行
                    lines.append(f"{role}：{content}")
            if lines:
                history_block = (
                    "\n以下是历史对话记录，请结合上下文回答最新问题：\n"
                    + "\n".join(lines)
                    + "\n"
                )  # 生成提示词
        return f"""系统提示词：
{system_prompt}
##
{history_block}
##
用户问题：
{query}
"""

    def _split_reasoning_and_answer(self, raw_text: str, data: dict) -> tuple[str, str]:
        reasoning = ""

        possible_reasoning_fields = [
            data.get("thinking"),
            data.get("reasoning"),
            data.get("thought"),
            data.get("message", {}).get("thinking") if isinstance(data.get("message"), dict) else None,
            data.get("message", {}).get("reasoning") if isinstance(data.get("message"), dict) else None,
            data.get("message", {}).get("thought") if isinstance(data.get("message"), dict) else None,
        ]
        for item in possible_reasoning_fields:
            if item:
                reasoning = str(item).strip()
                break
        answer = (
            raw_text
            or data.get("response", "")
            or (
                data.get("message", {}).get("content", "")
                if isinstance(data.get("message"), dict)
                else ""
            )
            or ""
        )
        # 格式1：<think>...</think>
        think_match = re.search(
            r"<think>(.*?)</think>",
            answer,
            flags=re.DOTALL | re.IGNORECASE,
        )
        if think_match:
            reasoning = think_match.group(1).strip()
            answer = re.sub(
                r"<think>.*?</think>",
                "",
                answer,
                flags=re.DOTALL | re.IGNORECASE,
            ).strip()
            return reasoning, answer
        # 格式2：缺少开头 <think>，但有 </think>
        if "</think>" in answer:
            parts = answer.split("</think>", 1)
            reasoning = parts[0].replace("<think>", "").strip()
            answer = parts[1].strip()
            return reasoning, answer
        # 格式3：Ollama 终端常见显示：Thinking... ...done thinking.
        thinking_match = re.search(
            r"Thinking\.\.\.(.*?)\.\.\.done thinking\.",
            answer,
            flags=re.DOTALL | re.IGNORECASE,
        )
        if thinking_match:
            reasoning = thinking_match.group(1).strip()
            answer = re.sub(
                r"Thinking\.\.\..*?\.\.\.done thinking\.",
                "",
                answer,
                flags=re.DOTALL | re.IGNORECASE,
            ).strip()
            return reasoning, answer
        return reasoning.strip(), answer.strip()

    def chat(
        self,
        query: str,
        system_prompt: str,
        model_name: str | None = None,
        temperature: float = 0.7,
        top_p: float = 0.9,
        ##
        history: list[dict] | None = None,
        ##
    ) -> dict:
        model = model_name or settings.OLLAMA_MODEL
        prompt = self._build_prompt(query, system_prompt, history)

        session = requests.Session()
        session.trust_env = False

        response = session.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": self._build_options(temperature, top_p),
            },
            timeout=120,
        )
        if response.status_code != 200:
            raise RuntimeError(
                f"Ollama调用失败：{response.status_code}，内容：{response.text}"
            )
        data = response.json()
        raw_answer = data.get("response", "")
        reasoning, final_answer = self._split_reasoning_and_answer(
            raw_text=raw_answer,
            data=data,
        )

        return {
            "answer": final_answer,
            "reasoning": reasoning,
            "model_provider": "ollama",
            "model_name": model,
            "total_tokens": data.get("prompt_eval_count", 0) + data.get("eval_count", 0),
        }

    def chat_stream(
        self,
        query: str,
        system_prompt: str,
        model_name: str | None = None,
        temperature: float = 0.7,
        top_p: float = 0.9,
        history: list[dict] | None = None,
    ):
        """Ollama 流式生成：解析 /api/generate 的 NDJSON 逐行输出。

        产出格式：{"reasoning": str} / {"content": str} / {"done": True, ...汇总...}
        """
        model = model_name or settings.OLLAMA_MODEL
        prompt = self._build_prompt(query, system_prompt, history)

        session = requests.Session()
        session.trust_env = False
        answer_parts: list[str] = []
        reasoning_parts: list[str] = []
        prompt_tokens = 0
        eval_tokens = 0
        try:
            with session.post(
                f"{settings.OLLAMA_BASE_URL}/api/generate",
                json={
                    "model": model,
                    "prompt": prompt,
                    "stream": True,
                    "options": self._build_options(temperature, top_p),
                },
                stream=True,
                timeout=(10, 180),
            ) as response:
                if response.status_code != 200:
                    raise RuntimeError(
                        f"Ollama调用失败：{response.status_code}，内容：{response.text}"
                    )
                for raw_line in response.iter_lines(decode_unicode=True):
                    if not raw_line:
                        continue
                    data = json.loads(raw_line)
                    # 新版 Ollama 会把思考过程放在 thinking 字段
                    thinking = data.get("thinking") or ""
                    if thinking:
                        reasoning_parts.append(thinking)
                        yield {"reasoning": thinking}
                    piece = data.get("response") or ""
                    if piece:
                        answer_parts.append(piece)
                        yield {"content": piece}
                    if data.get("done"):
                        prompt_tokens = int(data.get("prompt_eval_count") or 0)
                        eval_tokens = int(data.get("eval_count") or 0)
                        break
        finally:
            session.close()

        raw_answer = "".join(answer_parts)
        # deepseek-r1 有时把思考过程内联成 <think>...</think>，流式结束后统一剥离
        reasoning, final_answer = self._split_reasoning_and_answer(raw_text=raw_answer, data={})
        if not reasoning and reasoning_parts:
            reasoning = "".join(reasoning_parts)
        yield {
            "done": True,
            "answer": final_answer,
            "reasoning": reasoning,
            "model_provider": "ollama",
            "model_name": model,
            "total_tokens": prompt_tokens + eval_tokens,
        }

    @staticmethod
    def _normalize_ollama_messages(messages: list[dict]) -> list[dict]:
        """将 OpenAI 风格的 tool_calls/tool 消息转为 Ollama /api/chat 兼容格式。"""
        out: list[dict] = []
        for msg in messages:
            role = msg.get("role", "user")
            item: dict = {"role": role, "content": msg.get("content") or ""}
            if role == "assistant" and msg.get("tool_calls"):
                tc_list = []
                for tc in msg["tool_calls"]:
                    fn = tc.get("function") or {}
                    raw_args = fn.get("arguments", tc.get("arguments", "{}"))
                    if isinstance(raw_args, str):
                        try:
                            parsed_args = json.loads(raw_args) if raw_args.strip() else {}
                        except json.JSONDecodeError:
                            parsed_args = {}
                    elif isinstance(raw_args, dict):
                        parsed_args = raw_args
                    else:
                        parsed_args = {}
                    tc_list.append({
                        "function": {
                            "name": fn.get("name", tc.get("name", "")),
                            "arguments": parsed_args,
                        }
                    })
                item["tool_calls"] = tc_list
            if role == "tool" and msg.get("name"):
                item["tool_name"] = msg["name"]
            out.append(item)
        return out

    @staticmethod
    def _normalize_tool_calls(raw_calls: list | None) -> list[dict]:
        normalized: list[dict] = []
        for idx, tc in enumerate(raw_calls or []):
            fn = tc.get("function") if isinstance(tc, dict) else None
            if not isinstance(fn, dict):
                continue
            name = fn.get("name") or ""
            args = fn.get("arguments")
            if isinstance(args, dict):
                arg_str = json.dumps(args, ensure_ascii=False)
            elif isinstance(args, str):
                arg_str = args
            else:
                arg_str = "{}"
            normalized.append({
                "id": tc.get("id") or f"ollama_call_{idx}",
                "name": name,
                "arguments": arg_str,
            })
        return normalized

    @staticmethod
    def _fallback_parse_tool_call(text: str) -> list[dict]:
        """当本地模型未触发原生 tool_calls 时，尝试解析文本中的 {"tool_call": ...} 块。"""
        if not text:
            return []
        match = re.search(r"\{[\s\S]*\"tool_call\"\s*:\s*\{[\s\S]*\}\s*\}", text)
        if not match:
            return []
        try:
            payload = json.loads(match.group(0))
        except json.JSONDecodeError:
            return []
        tc = payload.get("tool_call")
        if not isinstance(tc, dict) or not tc.get("name"):
            return []
        args = tc.get("arguments") or {}
        arg_str = json.dumps(args, ensure_ascii=False) if isinstance(args, dict) else str(args)
        return [{"id": "ollama_fallback_0", "name": str(tc["name"]), "arguments": arg_str}]

    def chat_with_tools(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        model_name: str | None = None,
        temperature: float = 0.2,
        top_p: float = 0.9,
    ) -> dict:
        """通过 Ollama /api/chat 调用工具，保持与 DeepSeekService 一致的返回结构。"""
        model = model_name or settings.OLLAMA_MODEL
        payload: dict = {
            "model": model,
            "messages": self._normalize_ollama_messages(messages),
            "stream": False,
            "options": self._build_options(temperature, top_p),
        }
        if tools:
            payload["tools"] = tools

        session = requests.Session()
        session.trust_env = False
        try:
            response = session.post(f"{settings.OLLAMA_BASE_URL}/api/chat", json=payload, timeout=120)
            if response.status_code != 200:
                raise RuntimeError(f"Ollama调用失败：{response.status_code}，内容：{response.text}")
            data = response.json()
        finally:
            session.close()

        msg = data.get("message") or {}
        raw_content = msg.get("content") or ""
        reasoning, final_content = self._split_reasoning_and_answer(raw_text=raw_content, data=data)
        tool_calls = self._normalize_tool_calls(msg.get("tool_calls"))
        if tools and not tool_calls:
            tool_calls = self._fallback_parse_tool_call(final_content)
            if tool_calls:
                final_content = ""
        return {
            "content": final_content,
            "reasoning": reasoning,
            "tool_calls": tool_calls,
            "finish_reason": "tool_calls" if tool_calls else (data.get("done_reason") or "stop"),
            "model_provider": "ollama",
            "model_name": model,
            "total_tokens": int(data.get("prompt_eval_count") or 0) + int(data.get("eval_count") or 0),
        }

    def chat_with_tools_stream(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        model_name: str | None = None,
        temperature: float = 0.2,
        top_p: float = 0.9,
    ):
        """Ollama /api/chat 流式工具调用，产出 reasoning / content 分片及最终 done 汇总。"""
        model = model_name or settings.OLLAMA_MODEL
        payload: dict = {
            "model": model,
            "messages": self._normalize_ollama_messages(messages),
            "stream": True,
            "options": self._build_options(temperature, top_p),
        }
        if tools:
            payload["tools"] = tools

        session = requests.Session()
        session.trust_env = False
        content_parts: list[str] = []
        reasoning_parts: list[str] = []
        raw_tool_calls: list[dict] = []
        prompt_tokens = 0
        eval_tokens = 0
        done_reason = "stop"
        try:
            with session.post(
                f"{settings.OLLAMA_BASE_URL}/api/chat",
                json=payload,
                stream=True,
                timeout=(10, 180),
            ) as response:
                if response.status_code != 200:
                    raise RuntimeError(f"Ollama调用失败：{response.status_code}，内容：{response.text}")
                for raw_line in response.iter_lines(decode_unicode=True):
                    if not raw_line:
                        continue
                    data = json.loads(raw_line)
                    msg = data.get("message") or {}
                    thinking = msg.get("thinking") or data.get("thinking") or ""
                    if thinking:
                        reasoning_parts.append(thinking)
                        yield {"reasoning": thinking}
                    piece = msg.get("content") or ""
                    if piece:
                        content_parts.append(piece)
                        yield {"content": piece}
                    if msg.get("tool_calls"):
                        raw_tool_calls.extend(msg["tool_calls"])
                    if data.get("done"):
                        prompt_tokens = int(data.get("prompt_eval_count") or 0)
                        eval_tokens = int(data.get("eval_count") or 0)
                        done_reason = data.get("done_reason") or "stop"
                        break
        finally:
            session.close()

        raw_content = "".join(content_parts)
        reasoning, final_content = self._split_reasoning_and_answer(raw_text=raw_content, data={})
        if not reasoning and reasoning_parts:
            reasoning = "".join(reasoning_parts)
        tool_calls = self._normalize_tool_calls(raw_tool_calls)
        if tools and not tool_calls:
            tool_calls = self._fallback_parse_tool_call(final_content)
            if tool_calls:
                final_content = ""
        yield {
            "done": True,
            "content": final_content,
            "reasoning": reasoning,
            "tool_calls": tool_calls,
            "finish_reason": "tool_calls" if tool_calls else done_reason,
            "model_provider": "ollama",
            "model_name": model,
            "total_tokens": prompt_tokens + eval_tokens,
        }
