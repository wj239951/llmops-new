# 运行日志接口，查询当前登录用户最近的模型调用记录。
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.models.chat_log import ChatLog

router = APIRouter(prefix="/logs", tags=["Logs"])


@router.get("")
def list_logs(
    page: int = 1,
    page_size: int = 10,
    status: str | None = None,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    owner_clause = (
        ChatLog.user_id.is_(None)
        if current_user.id is None
        else (ChatLog.user_id == current_user.id)
    )
    q = db.query(ChatLog).filter(owner_clause)
    if status:
        q = q.filter(ChatLog.status == status)
    total = q.count()
    rows = (
        q.order_by(ChatLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "items": [
            {
                "id": row.id,
                "user_input": row.user_input,
                "assistant_output": row.assistant_output,
                "model_provider": row.model_provider,
                "model_name": row.model_name,
                "prompt_name": row.prompt_name,
                "total_tokens": row.total_tokens,
                "latency_ms": row.latency_ms,
                "timings": row.timings,
                "status": row.status,
                "error_message": row.error_message,
                "created_at": row.created_at,
            }
            for row in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
