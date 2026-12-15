# -*- coding: utf-8 -*-
"""pytest 公共 fixture。

关键点：在 import app 之前 patch 掉 chromadb.PersistentClient ——
否则 rag_service 模块在 import 时就会打开真实 Chroma（甚至触发 l2→cosine 重建）。
"""
import os

# 测试不应该依赖开发机本地 .env（比如开发机上开启了 RAG_RERANK_ENABLED）。
# pydantic-settings 里环境变量优先级高于 .env，因此在 import app 之前关掉这些可选链路。
os.environ.setdefault("RAG_RERANK_ENABLED", "false")
os.environ.setdefault("RAG_HYBRID_ENABLED", "false")

import chromadb
from unittest.mock import MagicMock, patch

# 让 rag_service 的 _open_vectorstore() 不碰真实 Chroma
_fake_collection = MagicMock()
_fake_collection.metadata = {"hnsw:space": "cosine"}
_fake_client = MagicMock()
_fake_client.get_collection.return_value = _fake_collection
patch("chromadb.PersistentClient", return_value=_fake_client).start()

# 向量化同样不许走网络：CI 没有 Ollama，开发机能过只是因为本机 Ollama 恰好在跑。
# embeddings 是 pydantic 模型（OllamaEmbeddings），实例属性不让 patch，故 patch 类方法；
# vectorstore 在 import 时持有同一个对象，类方法覆盖后 add_texts / 检索都走假向量。
from app.services import rag_service  # noqa: E402


def _fake_vector(text: str) -> list[float]:
    seed = sum(text.encode("utf-8")) % 97
    return [((seed + i) % 13) / 13.0 for i in range(8)]


_emb_cls = type(rag_service.embeddings)
patch.object(_emb_cls, "embed_documents",
             lambda self, texts: [_fake_vector(t) for t in texts]).start()
patch.object(_emb_cls, "embed_query", lambda self, text: _fake_vector(text)).start()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

# 确保模型注册到 Base.metadata（和 database.init_db 里 import 的一致）
import app.models.user  # noqa: E402,F401
import app.models.prompt  # noqa: F402,F401
import app.models.knowledge  # noqa: E402,F401
import app.models.chat_log  # noqa: E402,F401
import app.models.conversation  # noqa: E402,F401
import app.models.ops  # noqa: E402,F401

from app.core.database import Base, get_db  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def db_engine():
    """每个测试一个独立的 SQLite in-memory 数据库（不碰 MySQL）。"""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def db_session(db_engine):
    Session = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    db = Session()
    yield db
    db.close()


@pytest.fixture()
def client(db_engine):
    """FastAPI TestClient，把 get_db 依赖换成 SQLite。"""
    TestingSession = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    c = TestClient(app)
    yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def auth_headers():
    return {"Authorization": f"Bearer {settings.DEMO_PASSWORD}"}
