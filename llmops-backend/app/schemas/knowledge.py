# 知识库文档新增、返回数据结构。
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class KnowledgeCreate(BaseModel):
    title: str
    content: str
    source: str | None = None


class KnowledgeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None = None
    is_system: bool = True
    title: str
    content: str
    source: str | None = None
    created_at: datetime


class KnowledgeUpdate(BaseModel):
    title: str | None = None
    content: str | None = None
    source: str | None = None


class KnowledgePage(BaseModel):
    """分页响应：给前端表格用，total 供分页条计算页数。"""

    items: list[KnowledgeOut]
    total: int
    page: int
    page_size: int
