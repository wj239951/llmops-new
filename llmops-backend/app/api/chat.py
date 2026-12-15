# 聊天接口：POST /api/chat（非流式）与 POST /api/chat/stream（SSE 流式，按登录用户隔离 + 独立线程安全 Session）。
import contextlib
import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["Chat"])
service = ChatService()

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _sse(item: dict) -> str:
    """把事件字典序列化为 SSE 帧。"""
    data = json.dumps(item.get("data") or {}, ensure_ascii=False)
    return f"event: {item.get('event', 'message')}\ndata: {data}\n\n"


@router.get("/options")
def chat_options():
    """前端精排 / 输入清洗开关的初始状态：只读服务端配置，不触发模型加载。"""
    return {
        "rerank_enabled": bool(settings.RAG_RERANK_ENABLED),
        "rerank_model": settings.RAG_RERANK_MODEL,
        "hybrid_enabled": bool(settings.RAG_HYBRID_ENABLED),
        "score_threshold_cosine": settings.RAG_SCORE_THRESHOLD,
        "score_threshold_rerank": settings.RAG_RERANK_SCORE_THRESHOLD,
        "clean_mode": settings.INPUT_CLEAN_MODE,
        "clean_enabled": settings.INPUT_CLEAN_MODE in ("rule", "model"),
        "clean_fallback": settings.INPUT_CLEAN_FALLBACK,
        "clean_model_allowed": bool(settings.INPUT_CLEAN_MODEL_ALLOWED),
        "agent_enabled": bool(settings.AGENT_ENABLED),
    }


@router.post("", response_model=ChatResponse)
def chat(
    req: ChatRequest,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    return service.chat(db, req, user_id=current_user.id)


@contextlib.contextmanager
def _stream_db_session(request: Request):
    """为 SSE 流式请求提供生命周期受生成器自身托管的独立 Session，兼容单元测试 dependency_overrides。"""
    provider = request.app.dependency_overrides.get(get_db, get_db)
    gen = provider()
    db = next(gen)
    try:
        yield db
    finally:
        with contextlib.suppress(StopIteration):
            next(gen)


@router.post("/stream")
def chat_stream(
    req: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """流式对话（SSE）：进入流之前先校验 conversation_id 归属权并立即释放路由层连接；
    流内部按需短持连接，LLM 漫长生成期间不占用数据库连接池。"""
    service.assert_conversation_access(db, req.conversation_id, current_user.id)
    db.close()
    uid = current_user.id

    def event_source():
        try:
            with _stream_db_session(request) as stream_db:
                for item in service.stream(stream_db, req, user_id=uid):
                    yield _sse(item)
        except Exception as exc:
            yield _sse({"event": "error", "data": {"message": str(exc)}})

    return StreamingResponse(event_source(), media_type="text/event-stream", headers=SSE_HEADERS)
