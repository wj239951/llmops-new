# 会话管理接口：列表、新建、获取聊天记录、删除（按登录用户严格隔离）。
import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.models.chat_log import ChatLog
from app.models.conversation import Conversation
from app.services.chat_service import ChatService

router = APIRouter(prefix="/conversations", tags=["Conversations"])
_chat_svc = ChatService()


def _user_clause(col, user_id: int | None):
    return col.is_(None) if user_id is None else (col == user_id)


@router.get("")
def list_conversations(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """获取当前用户的所有会话，按更新时间倒序。"""
    rows = (
        db.query(Conversation)
        .filter(_user_clause(Conversation.user_id, current_user.id))
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    return [
        {
            "id": row.id,
            "title": row.title,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }
        for row in rows
    ]


@router.post("")
def create_conversation(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """为当前用户创建新会话。"""
    new_id = str(uuid.uuid4())
    conv = Conversation(id=new_id, user_id=current_user.id, title="新会话")
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return {
        "id": conv.id,
        "title": conv.title,
        "created_at": conv.created_at,
        "updated_at": conv.updated_at,
    }


@router.get("/{conversation_id}/messages")
def get_messages(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """获取当前用户某个会话的聊天记录。"""
    _chat_svc.assert_conversation_access(db, conversation_id, current_user.id)
    logs = (
        db.query(ChatLog)
        .filter(
            ChatLog.conversation_id == conversation_id,
            _user_clause(ChatLog.user_id, current_user.id),
            ChatLog.status == "success",
        )
        .order_by(ChatLog.created_at.asc())
        .all()
    )
    return [
        {
            "user_input": log.user_input,
            "assistant_output": log.assistant_output,
            "model_provider": log.model_provider,
            "model_name": log.model_name,
            "created_at": log.created_at,
        }
        for log in logs
    ]


@router.delete("/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """删除当前用户的会话及其聊天记录。"""
    _chat_svc.assert_conversation_access(db, conversation_id, current_user.id)
    db.query(ChatLog).filter(
        ChatLog.conversation_id == conversation_id,
        _user_clause(ChatLog.user_id, current_user.id),
    ).delete()
    db.query(Conversation).filter(
        Conversation.id == conversation_id,
        _user_clause(Conversation.user_id, current_user.id),
    ).delete()
    db.commit()
    return {"deleted": conversation_id}
