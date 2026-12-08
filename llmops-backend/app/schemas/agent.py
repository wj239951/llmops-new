# -*- coding: utf-8 -*-
"""Agent API 请求与响应 Pydantic 模型。"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class AgentRunRequest(BaseModel):
    query: str = Field(..., min_length=1)
    conversation_id: str | None = None
    memory_enabled: bool = True
    model_provider: str | None = None
    model_name: str | None = None
    temperature: float = 0.2
    top_p: float = 0.9
    use_rerank: bool | None = None
    use_clean: bool | None = None
    image_base64: str | None = None
    max_steps: int | None = None
    require_approval: bool = True

    @field_validator("conversation_id", mode="before")
    @classmethod
    def empty_str_to_none(cls, v: str | None) -> str | None:
        return v or None


class AgentApprovalRequest(BaseModel):
    approved: bool
    modified_args: dict[str, Any] | None = None
    comment: str | None = None


class AgentToolOut(BaseModel):
    name: str
    description: str
    category: str
    requires_approval: bool
    source: str = "builtin"
    parameters: dict[str, Any]


class AgentStepOut(BaseModel):
    step: int
    tool_name: str
    arguments: dict[str, Any] = {}
    status: str
    latency_ms: int = 0
    result_preview: str = ""
    error: str | None = None


class AgentPendingApprovalOut(BaseModel):
    run_id: str
    step: int
    tool_call_id: str
    tool_name: str
    arguments: dict[str, Any]
    reason: str


class AgentRunResponse(BaseModel):
    run_id: str
    status: str  # completed | awaiting_approval | rejected | failed
    answer: str = ""
    reasoning: str | None = None
    model_provider: str
    model_name: str
    total_tokens: int = 0
    latency_ms: int = 0
    conversation_id: str | None = None
    rag_status: str = "off"
    sources: list[dict[str, Any]] = []
    steps: list[AgentStepOut] = []
    pending_approval: AgentPendingApprovalOut | None = None
    clean: dict[str, Any] | None = None
    image: dict[str, Any] | None = None


class AgentTraceOut(BaseModel):
    id: int
    run_id: str
    conversation_id: str | None
    step_index: int
    span_type: str
    name: str
    input_json: dict[str, Any] | None = None
    output_json: dict[str, Any] | None = None
    status: str
    latency_ms: int
    tokens: int
    created_at: datetime


class WorkOrderOut(BaseModel):
    id: int
    order_no: str
    equipment_code: str
    fault_code: str | None
    title: str
    description: str
    priority: str
    status: str
    requested_by: str
    approved_by: str | None
    created_at: datetime
    updated_at: datetime


class WorkOrderStatusUpdate(BaseModel):
    status: Literal["open", "in_progress", "completed", "cancelled"]


class AgentRunSummaryOut(BaseModel):
    run_id: str
    conversation_id: str | None = None
    user_query: str = ""
    status: str
    model_provider: str = ""
    model_name: str = ""
    step_count: int = 0
    span_count: int = 0
    total_tokens: int = 0
    latency_ms: int = 0
    tools_used: list[str] = []
    created_at: datetime
    updated_at: datetime


class AgentRunListOut(BaseModel):
    items: list[AgentRunSummaryOut]
    total: int
    page: int
    page_size: int
