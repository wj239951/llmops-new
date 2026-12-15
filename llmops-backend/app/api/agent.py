# -*- coding: utf-8 -*-
"""Agent 路由：工具发现、同步/流式运行、HITL 审批恢复、执行轨迹与工单查询（全链路多用户隔离）。"""
from __future__ import annotations

import contextlib
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.agent.runtime import AgentRuntime
from app.core.config import settings
from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.models.ops import AgentCheckpoint, AgentTraceSpan, WorkOrder
from app.schemas.agent import (
    AgentApprovalRequest,
    AgentRunListOut,
    AgentRunRequest,
    AgentRunResponse,
    AgentToolOut,
    AgentTraceOut,
    WorkOrderOut,
    WorkOrderStatusUpdate,
)
from app.services.chat_service import ChatService

router = APIRouter(prefix="/agent", tags=["Agent"])
runtime = AgentRuntime()
_chat_svc = ChatService()

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _sse(item: dict) -> str:
    data = json.dumps(item.get("data") or {}, ensure_ascii=False)
    return f"event: {item.get('event', 'message')}\ndata: {data}\n\n"


def _ensure_enabled() -> None:
    if not settings.AGENT_ENABLED:
        raise HTTPException(status_code=503, detail="Agent 功能当前已在服务端禁用")


def _owner_clause(col, user_id: int | None):
    return col.is_(None) if user_id is None else (col == user_id)


@contextlib.contextmanager
def _stream_db_session(request: Request):
    provider = request.app.dependency_overrides.get(get_db, get_db)
    gen = provider()
    db = next(gen)
    try:
        yield db
    finally:
        with contextlib.suppress(StopIteration):
            next(gen)


@router.get("/tools", response_model=list[AgentToolOut])
def list_tools():
    """返回已注册工具清单及 Schema（含是否需要人工审批标记）。"""
    runtime._ensure_mcp_tools()
    return runtime.registry.public_specs()


@router.post("/run", response_model=AgentRunResponse)
def run_agent(
    req: AgentRunRequest,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    _ensure_enabled()
    return runtime.run(
        db,
        req,
        user_id=current_user.id,
        user_label=current_user.masked_account,
    )


@router.post("/stream")
def stream_agent(
    req: AgentRunRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    _ensure_enabled()
    _chat_svc.assert_conversation_access(db, req.conversation_id, current_user.id)
    db.close()
    uid = current_user.id
    label = current_user.masked_account

    def event_source():
        try:
            with _stream_db_session(request) as stream_db:
                for item in runtime.run_stream(stream_db, req, user_id=uid, user_label=label):
                    yield _sse(item)
        except Exception as exc:
            yield _sse({"event": "error", "data": {"message": str(exc)}})

    return StreamingResponse(event_source(), media_type="text/event-stream", headers=SSE_HEADERS)


@router.post("/runs/{run_id}/approve", response_model=AgentRunResponse)
def approve_agent_run(
    run_id: str,
    req: AgentApprovalRequest,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    _ensure_enabled()
    try:
        return runtime.resume(
            db,
            run_id,
            req.approved,
            req.modified_args,
            req.comment,
            user_id=current_user.id,
            user_label=current_user.masked_account,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/runs/{run_id}/approve/stream")
def approve_agent_run_stream(
    run_id: str,
    req: AgentApprovalRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    _ensure_enabled()
    cp = (
        db.query(AgentCheckpoint)
        .filter(
            AgentCheckpoint.run_id == run_id,
            _owner_clause(AgentCheckpoint.user_id, current_user.id),
        )
        .first()
    )
    if cp is None:
        raise HTTPException(status_code=404, detail=f"未找到运行记录 run_id={run_id}")
    if cp.status != "awaiting_approval":
        raise HTTPException(status_code=409, detail=f"当前运行状态为 '{cp.status}'，无法重复审批。")
    db.close()

    uid = current_user.id
    label = current_user.masked_account

    def event_source():
        try:
            with _stream_db_session(request) as stream_db:
                for item in runtime.resume_stream(
                    stream_db,
                    run_id,
                    req.approved,
                    req.modified_args,
                    req.comment,
                    user_id=uid,
                    user_label=label,
                ):
                    yield _sse(item)
        except Exception as exc:
            yield _sse({"event": "error", "data": {"message": str(exc), "run_id": run_id}})

    return StreamingResponse(event_source(), media_type="text/event-stream", headers=SSE_HEADERS)


@router.get("/runs", response_model=AgentRunListOut)
def list_agent_runs(
    page: int = 1,
    page_size: int = 10,
    status: str | None = None,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """分页查询当前用户的 Agent 运行列表，聚合 Trace Span 数、耗时、Tokens 与调用过的工具名。"""
    q = db.query(AgentCheckpoint).filter(
        _owner_clause(AgentCheckpoint.user_id, current_user.id)
    )
    if status:
        q = q.filter(AgentCheckpoint.status == status.strip())
    total = q.count()
    rows = (
        q.order_by(AgentCheckpoint.updated_at.desc(), AgentCheckpoint.created_at.desc())
        .offset((max(page, 1) - 1) * max(page_size, 1))
        .limit(max(page_size, 1))
        .all()
    )

    run_ids = [r.run_id for r in rows]
    spans_by_run: dict[str, list[AgentTraceSpan]] = {}
    if run_ids:
        for sp in (
            db.query(AgentTraceSpan)
            .filter(
                AgentTraceSpan.run_id.in_(run_ids),
                _owner_clause(AgentTraceSpan.user_id, current_user.id),
            )
            .order_by(AgentTraceSpan.id.asc())
            .all()
        ):
            spans_by_run.setdefault(sp.run_id, []).append(sp)

    items = []
    for cp in rows:
        state = cp.state_json or {}
        spans = spans_by_run.get(cp.run_id, [])
        tools_used: list[str] = []
        seen_tools: set[str] = set()
        span_tokens = 0
        span_latency = 0
        for sp in spans:
            span_tokens += int(sp.tokens or 0)
            span_latency += int(sp.latency_ms or 0)
            if sp.span_type == "tool" and sp.name not in seen_tools:
                seen_tools.add(sp.name)
                tools_used.append(sp.name)
        steps_list = state.get("steps") or state.get("steps_log") or []
        items.append({
            "run_id": cp.run_id,
            "conversation_id": cp.conversation_id,
            "user_query": state.get("user_query") or "",
            "status": cp.status,
            "model_provider": state.get("provider") or "",
            "model_name": state.get("model_name") or "",
            "step_count": len(steps_list),
            "span_count": len(spans),
            "total_tokens": int(state.get("total_tokens") or span_tokens),
            "latency_ms": int(state.get("latency_ms") or span_latency),
            "tools_used": tools_used,
            "created_at": cp.created_at,
            "updated_at": cp.updated_at,
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/runs/{run_id}/traces", response_model=list[AgentTraceOut])
def get_run_traces(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    cp = (
        db.query(AgentCheckpoint)
        .filter(
            AgentCheckpoint.run_id == run_id,
            _owner_clause(AgentCheckpoint.user_id, current_user.id),
        )
        .first()
    )
    if cp is None:
        # 兼容无 checkpoint 但直接写过 trace 的单元测试场景，仍严格限制 user_id
        rows = (
            db.query(AgentTraceSpan)
            .filter(
                AgentTraceSpan.run_id == run_id,
                _owner_clause(AgentTraceSpan.user_id, current_user.id),
            )
            .order_by(AgentTraceSpan.id.asc())
            .all()
        )
    else:
        rows = (
            db.query(AgentTraceSpan)
            .filter(
                AgentTraceSpan.run_id == run_id,
                _owner_clause(AgentTraceSpan.user_id, current_user.id),
            )
            .order_by(AgentTraceSpan.id.asc())
            .all()
        )
    return [
        {
            "id": r.id,
            "run_id": r.run_id,
            "conversation_id": r.conversation_id,
            "step_index": r.step_index,
            "span_type": r.span_type,
            "name": r.name,
            "input_json": r.input_json,
            "output_json": r.output_json,
            "status": r.status,
            "latency_ms": r.latency_ms,
            "tokens": r.tokens,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/work-orders", response_model=list[WorkOrderOut])
def list_work_orders(
    equipment_code: str | None = None,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    q = db.query(WorkOrder).filter(_owner_clause(WorkOrder.user_id, current_user.id))
    if equipment_code:
        q = q.filter(WorkOrder.equipment_code == equipment_code.strip())
    rows = q.order_by(WorkOrder.id.desc()).limit(50).all()
    return [
        {
            "id": r.id,
            "order_no": r.order_no,
            "equipment_code": r.equipment_code,
            "fault_code": r.fault_code,
            "title": r.title,
            "description": r.description,
            "priority": r.priority,
            "status": r.status,
            "requested_by": r.requested_by,
            "approved_by": r.approved_by,
            "created_at": r.created_at,
            "updated_at": r.updated_at,
        }
        for r in rows
    ]


@router.patch("/work-orders/{order_no}", response_model=WorkOrderOut)
def update_work_order_status(
    order_no: str,
    body: WorkOrderStatusUpdate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    wo = (
        db.query(WorkOrder)
        .filter(
            WorkOrder.order_no == order_no.strip(),
            _owner_clause(WorkOrder.user_id, current_user.id),
        )
        .first()
    )
    if wo is None:
        raise HTTPException(status_code=404, detail=f"未找到工单 {order_no}")
    wo.status = body.status
    wo.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(wo)
    return {
        "id": wo.id,
        "order_no": wo.order_no,
        "equipment_code": wo.equipment_code,
        "fault_code": wo.fault_code,
        "title": wo.title,
        "description": wo.description,
        "priority": wo.priority,
        "status": wo.status,
        "requested_by": wo.requested_by,
        "approved_by": wo.approved_by,
        "created_at": wo.created_at,
        "updated_at": wo.updated_at,
    }
