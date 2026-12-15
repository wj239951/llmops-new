# -*- coding: utf-8 -*-
"""标准化工具注册中心与 5 个工业运维工具（RAG / 台账 / 备件 / 确定性计算 / 工单写入）。"""
from __future__ import annotations

import ast
import json
import operator
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.ops import Equipment, SparePart, WorkOrder, seed_default_ops_data
from app.services.hybrid_service import current_search_user_id
from app.services.rag_service import RAGService, RetrievalFailed


@dataclass
class ToolContext:
    """单次 Agent 执行期间透传给工具的上下文，收集引用来源与 RAG 状态。"""

    db: Session
    rag_service: RAGService
    use_rerank: bool | None = None
    collected_sources: list[dict] = field(default_factory=list)
    rag_status: str = "off"
    approved_by: str | None = None
    user_id: int | None = None
    user_label: str = "agent"


@dataclass
class ToolSpec:
    name: str
    description: str
    category: str  # rag | database | compute | write | mcp
    args_schema: type[BaseModel] | None
    handler: Callable[[Any, ToolContext], dict]
    requires_approval: bool = False
    raw_parameters: dict[str, Any] | None = None
    source: str = "builtin"

    def _schema_dict(self) -> dict[str, Any]:
        if self.args_schema is not None:
            return self.args_schema.model_json_schema()
        return self.raw_parameters or {"type": "object", "properties": {}}

    def to_openai_tool(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self._schema_dict(),
            },
        }

    def to_public_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "requires_approval": self.requires_approval,
            "source": self.source,
            "parameters": self._schema_dict(),
        }


class ToolRegistry:
    """工具注册中心：负责暴露 OpenAI Schema、参数 Pydantic 校验与执行调度。"""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def to_openai_tools(self) -> list[dict]:
        return [spec.to_openai_tool() for spec in self._tools.values()]

    def public_specs(self) -> list[dict]:
        return [spec.to_public_dict() for spec in self._tools.values()]

    def validate_and_parse(
        self, name: str, raw_arguments: str | dict | None
    ) -> tuple[BaseModel | dict[str, Any] | None, str | None]:
        spec = self._tools.get(name)
        if spec is None:
            return None, f"未知工具 '{name}'，请从已注册工具列表中选择。"

        if raw_arguments is None:
            payload: dict[str, Any] = {}
        elif isinstance(raw_arguments, dict):
            payload = raw_arguments
        elif isinstance(raw_arguments, str):
            text = raw_arguments.strip()
            if not text:
                payload = {}
            else:
                try:
                    loaded = json.loads(text)
                except json.JSONDecodeError as exc:
                    return None, f"参数 JSON 解析失败：{exc}"
                if not isinstance(loaded, dict):
                    return None, "工具参数必须是 JSON 对象。"
                payload = loaded
        else:
            return None, "不支持的参数类型。"

        if spec.args_schema is None:
            return payload, None

        try:
            parsed = spec.args_schema.model_validate(payload)
        except ValidationError as exc:
            return None, f"参数校验失败：{exc}"
        return parsed, None

    def execute(self, name: str, parsed_args: BaseModel | dict[str, Any], ctx: ToolContext) -> dict:
        spec = self._tools.get(name)
        if spec is None:
            return {"error": "unknown_tool", "message": f"未知工具：{name}"}
        return spec.handler(parsed_args, ctx)


# ── 工具 1：search_knowledge_base（Agentic RAG）──────────────────────
class SearchKnowledgeArgs(BaseModel):
    query: str = Field(..., min_length=1, max_length=500, description="用于检索工业手册/规程的查询语句，建议包含设备型号或故障代码")
    top_k: int = Field(3, ge=1, le=6, description="返回片段数量上限（1-6）")
    use_rerank: bool | None = Field(None, description="可选：本次检索是否启用交叉编码器精排，不传则沿用请求配置")


def _handle_search_knowledge_base(args: SearchKnowledgeArgs, ctx: ToolContext) -> dict:
    effective_rerank = ctx.use_rerank if args.use_rerank is None else args.use_rerank
    search_tok = current_search_user_id.set(ctx.user_id)
    try:
        docs = ctx.rag_service.search(ctx.db, args.query, use_rerank=effective_rerank)
    except RetrievalFailed as exc:
        ctx.rag_status = "error"
        return {
            "rag_status": "error",
            "error": "retrieval_failed",
            "message": str(exc),
            "count": 0,
            "snippets": [],
            "hint": "向量检索通道不可用，请向用户说明检索失败原因，不要编造知识库结论。",
        }
    finally:
        current_search_user_id.reset(search_tok)

    _req, _avail, score_mode = ctx.rag_service.rerank_state(effective_rerank)
    if not docs:
        if ctx.rag_status == "off":
            ctx.rag_status = "no_hit"
        return {
            "rag_status": "no_hit",
            "score_mode": score_mode,
            "count": 0,
            "snippets": [],
            "hint": "未检索到过阈值片段。请尝试提取设备型号（如 ZX-1200）、故障码（如 E-021）或换用同义词改写 query 后重试一次。",
        }

    threshold, weak_margin, score_mode = ctx.rag_service.active_score_config(effective_rerank)
    top1 = docs[0].score
    exact_hit = getattr(docs[0], "match", "vector") == "exact"
    status = "hit" if exact_hit or top1 >= threshold + weak_margin else "weak_hit"
    if status == "hit" or ctx.rag_status in ("off", "no_hit", "error"):
        ctx.rag_status = status

    seen = {(s.get("title"), s.get("snippet")) for s in ctx.collected_sources}
    snippets = []
    for doc in docs[: args.top_k]:
        snippet_text = doc.content[:400]
        src_item = {
            "title": doc.title,
            "snippet": doc.content[:200],
            "source": doc.source,
            "score": doc.score,
            "match": getattr(doc, "match", "vector"),
        }
        key = (src_item["title"], src_item["snippet"])
        if key not in seen:
            seen.add(key)
            ctx.collected_sources.append(src_item)
        snippets.append({
            "title": doc.title,
            "content": snippet_text,
            "source": doc.source,
            "score": round(float(doc.score), 4),
            "match": getattr(doc, "match", "vector"),
        })

    hint = (
        "弱命中：相关度接近阈值，建议补充更具体的型号或故障现象再检索核实。"
        if status == "weak_hit"
        else "命中知识库，请严格依据返回的片段原文作答。"
    )
    return {
        "rag_status": status,
        "score_mode": score_mode,
        "count": len(snippets),
        "snippets": snippets,
        "hint": hint,
    }


# ── 工具 2：query_equipment_status（设备台账与近期工单）──────────────
class QueryEquipmentArgs(BaseModel):
    equipment_code: str | None = Field(None, description="设备编号（支持精确或模糊匹配），如 ZX-1200、GA-55")
    workshop: str | None = Field(None, description="车间名称关键字，如 一号车间、空压站")
    status: str | None = Field(None, description="设备状态过滤：running / fault / maintenance")


def _handle_query_equipment_status(args: QueryEquipmentArgs, ctx: ToolContext) -> dict:
    if ctx.db.query(Equipment.id).count() == 0:
        seed_default_ops_data(ctx.db)

    q = ctx.db.query(Equipment)
    if args.equipment_code:
        code = args.equipment_code.strip()
        q = q.filter(Equipment.code.ilike(f"%{code}%"))
    if args.workshop:
        q = q.filter(Equipment.workshop.ilike(f"%{args.workshop.strip()}%"))
    if args.status:
        q = q.filter(Equipment.status == args.status.strip())

    equipments = q.order_by(Equipment.id.asc()).limit(10).all()
    if not equipments:
        return {"count": 0, "equipments": [], "hint": "台账中未查到匹配设备，请核对设备编号或去掉过滤条件查看全部设备。"}

    codes = [e.code for e in equipments]
    wo_q = ctx.db.query(WorkOrder).filter(WorkOrder.equipment_code.in_(codes))
    if ctx.user_id is None:
        wo_q = wo_q.filter(WorkOrder.user_id.is_(None))
    else:
        wo_q = wo_q.filter(WorkOrder.user_id == ctx.user_id)
    recent_orders = wo_q.order_by(WorkOrder.id.desc()).limit(20).all()
    orders_by_code: dict[str, list[dict]] = {}
    for wo in recent_orders:
        orders_by_code.setdefault(wo.equipment_code, []).append({
            "order_no": wo.order_no,
            "fault_code": wo.fault_code,
            "title": wo.title,
            "priority": wo.priority,
            "status": wo.status,
            "created_at": wo.created_at.isoformat() if wo.created_at else None,
        })

    items = []
    for eq in equipments:
        since_last = eq.running_hours - eq.last_maintenance_hours
        remaining = eq.maintenance_interval_hours - since_last
        items.append({
            "code": eq.code,
            "name": eq.name,
            "workshop": eq.workshop,
            "status": eq.status,
            "running_hours": eq.running_hours,
            "maintenance_interval_hours": eq.maintenance_interval_hours,
            "last_maintenance_hours": eq.last_maintenance_hours,
            "hours_since_last_maintenance": since_last,
            "hours_until_next_maintenance": remaining,
            "specs": eq.specs or {},
            "recent_work_orders": orders_by_code.get(eq.code, [])[:5],
        })
    return {"count": len(items), "equipments": items}


# ── 工具 3：check_spare_parts（备件与耗材库存查询）────────────────────
class CheckSparePartsArgs(BaseModel):
    query: str | None = Field(None, description="备件名称或编号关键字，如 RL-2077、加热圈、热电偶")
    equipment_code: str | None = Field(None, description="关联设备编号，如 ZX-1200")
    low_stock_only: bool = Field(False, description="是否仅返回低于或等于安全库存的紧缺备件")


def _handle_check_spare_parts(args: CheckSparePartsArgs, ctx: ToolContext) -> dict:
    if ctx.db.query(SparePart.id).count() == 0:
        seed_default_ops_data(ctx.db)

    q = ctx.db.query(SparePart)
    if args.query:
        kw = f"%{args.query.strip()}%"
        q = q.filter(or_(SparePart.part_code.ilike(kw), SparePart.name.ilike(kw)))
    if args.equipment_code:
        q = q.filter(SparePart.equipment_code.ilike(f"%{args.equipment_code.strip()}%"))
    if args.low_stock_only:
        q = q.filter(SparePart.stock_qty <= SparePart.min_stock_qty)

    parts = q.order_by(SparePart.id.asc()).limit(20).all()
    items = [
        {
            "part_code": p.part_code,
            "name": p.name,
            "equipment_code": p.equipment_code,
            "stock_qty": p.stock_qty,
            "min_stock_qty": p.min_stock_qty,
            "unit": p.unit,
            "location": p.location,
            "is_low_stock": p.stock_qty <= p.min_stock_qty,
        }
        for p in parts
    ]
    return {"count": len(items), "parts": items}


# ── 工具 4：calculate_maintenance_metric（安全确定性计算）──────────────
_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_SAFE_FUNCS = {"round": round, "abs": abs, "min": min, "max": max}


def _eval_safe_ast(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_safe_ast(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        raise ValueError("仅允许数字常量。")
    if isinstance(node, ast.BinOp):
        op_fn = _BIN_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"不支持的运算符：{type(node.op).__name__}")
        left = _eval_safe_ast(node.left)
        right = _eval_safe_ast(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("指数绝对值过大。")
        return float(op_fn(left, right))
    if isinstance(node, ast.UnaryOp):
        op_fn = _UNARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"不支持的一元运算符：{type(node.op).__name__}")
        return float(op_fn(_eval_safe_ast(node.operand)))
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_FUNCS or node.keywords:
            raise ValueError("仅允许调用 round / abs / min / max。")
        fn = _SAFE_FUNCS[node.func.id]
        args = [_eval_safe_ast(a) for a in node.args]
        if node.func.id == "round" and len(args) == 2:
            return float(round(args[0], int(args[1])))
        return float(fn(*args))
    raise ValueError(f"表达式包含不允许的语法：{type(node).__name__}")


class CalculateMetricArgs(BaseModel):
    mode: Literal["eval_expr", "hours_until_due", "range_check"] = Field(
        "eval_expr",
        description="计算模式：eval_expr(算术表达式) / hours_until_due(剩余保养工时) / range_check(参数上下限越界判断)",
    )
    expression: str | None = Field(None, description="mode=eval_expr 时的数学表达式，如 (1480 - 1100) / 400")
    running_hours: float | None = Field(None, description="当前累计运行小时数")
    last_maintenance_hours: float | None = Field(None, description="上次保养时运行小时数")
    interval_hours: float | None = Field(None, description="保养周期小时数")
    value: float | None = Field(None, description="mode=range_check 时的实测值")
    min_val: float | None = Field(None, description="允许下限（含）")
    max_val: float | None = Field(None, description="允许上限（含）")


def _handle_calculate_metric(args: CalculateMetricArgs, ctx: ToolContext) -> dict:
    if args.mode == "eval_expr":
        if not args.expression or not args.expression.strip():
            return {"error": "missing_expression", "message": "eval_expr 模式必须提供 expression。"}
        try:
            tree = ast.parse(args.expression.strip(), mode="eval")
            val = _eval_safe_ast(tree)
        except Exception as exc:
            return {"error": "invalid_expression", "message": f"表达式不合法：{exc}"}
        rounded = int(val) if val.is_integer() else round(val, 6)
        return {"mode": "eval_expr", "expression": args.expression, "result": rounded}

    if args.mode == "hours_until_due":
        if args.running_hours is None or args.last_maintenance_hours is None or args.interval_hours is None:
            return {
                "error": "missing_parameters",
                "message": "hours_until_due 需要 running_hours、last_maintenance_hours、interval_hours。",
            }
        elapsed = args.running_hours - args.last_maintenance_hours
        remaining = args.interval_hours - elapsed
        return {
            "mode": "hours_until_due",
            "elapsed_hours": round(elapsed, 2),
            "remaining_hours": round(remaining, 2),
            "overdue": remaining <= 0,
        }

    # range_check
    if args.value is None:
        return {"error": "missing_parameters", "message": "range_check 需要提供 value。"}
    below = args.min_val is not None and args.value < args.min_val
    above = args.max_val is not None and args.value > args.max_val
    status = "below_min" if below else ("above_max" if above else "within_range")
    return {
        "mode": "range_check",
        "value": args.value,
        "min_val": args.min_val,
        "max_val": args.max_val,
        "in_range": not (below or above),
        "status": status,
    }


# ── 工具 5：create_work_order（高危写操作，默认触发 HITL 审批）────────
class CreateWorkOrderArgs(BaseModel):
    equipment_code: str = Field(..., min_length=1, max_length=64, description="设备编号，如 ZX-1200")
    title: str = Field(..., min_length=2, max_length=200, description="检修工单标题")
    description: str = Field(..., min_length=2, description="故障现象、核查依据与建议处理步骤")
    fault_code: str | None = Field(None, max_length=64, description="故障代码，如 E-021")
    priority: Literal["low", "medium", "high", "critical"] = Field("medium", description="工单优先级")


def _handle_create_work_order(args: CreateWorkOrderArgs, ctx: ToolContext) -> dict:
    order_no = f"WO-{datetime.utcnow().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    wo = WorkOrder(
        user_id=ctx.user_id,
        order_no=order_no,
        equipment_code=args.equipment_code.strip(),
        fault_code=args.fault_code.strip() if args.fault_code else None,
        title=args.title.strip(),
        description=args.description.strip(),
        priority=args.priority,
        status="open",
        requested_by=ctx.user_label or "agent",
        approved_by=ctx.approved_by,
    )
    ctx.db.add(wo)
    ctx.db.commit()
    ctx.db.refresh(wo)
    return {
        "created": True,
        "order_no": wo.order_no,
        "equipment_code": wo.equipment_code,
        "fault_code": wo.fault_code,
        "title": wo.title,
        "priority": wo.priority,
        "status": wo.status,
        "approved_by": wo.approved_by,
        "created_at": wo.created_at.isoformat() if wo.created_at else None,
    }


def build_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(ToolSpec(
        name="search_knowledge_base",
        description="检索工厂知识库，涵盖工业设备巡检手册、操作规程、常见故障处理指引、备件标准以及厂区规章制度（含安全作业票、差旅报销等）。遇到 no_hit 或 weak_hit 时应改写关键词重试。",
        category="rag",
        args_schema=SearchKnowledgeArgs,
        handler=_handle_search_knowledge_base,
        requires_approval=False,
    ))
    registry.register(ToolSpec(
        name="query_equipment_status",
        description="查询 MySQL 设备台账（设备状态、累计运行时长、距离下次保养工时、设备规格及近期工单记录）。",
        category="database",
        args_schema=QueryEquipmentArgs,
        handler=_handle_query_equipment_status,
        requires_approval=False,
    ))
    registry.register(ToolSpec(
        name="check_spare_parts",
        description="查询备件与耗材实时库存、安全库存阈值与库位信息，识别紧缺备件。",
        category="database",
        args_schema=CheckSparePartsArgs,
        handler=_handle_check_spare_parts,
        requires_approval=False,
    ))
    registry.register(ToolSpec(
        name="calculate_maintenance_metric",
        description="执行确定性数值计算（安全四则运算、剩余保养工时计算、温度/流量等运行参数越界校验），避免心算误差。",
        category="compute",
        args_schema=CalculateMetricArgs,
        handler=_handle_calculate_metric,
        requires_approval=False,
    ))
    registry.register(ToolSpec(
        name="create_work_order",
        description="向运维系统写入一张新的设备检修工单（高危写操作，默认需经人工审批确认后执行）。当用户已明确指定设备与检修要求并要求直接建单时，无需反复查询无关资料即可直接提交审批。",
        category="write",
        args_schema=CreateWorkOrderArgs,
        handler=_handle_create_work_order,
        requires_approval=True,
    ))
    return registry
