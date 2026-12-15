# -*- coding: utf-8 -*-
"""多用户高并发压力与竞态隔离测试：
使用真实多连接 QueuePool（WAL 模式文件库，模拟线上 MySQL 多连接池并发行为）：
1. 多用户同时发起 SSE 流式对话 + RAG 检索（带人工延迟强制线程交错），验证 ContextVar / Session 零串号。
2. 混合检索 BM25 并发检索与并发 invalidate() 重建，验证零 NoneType 竞态崩溃。
3. 多用户并发异步上传知识库文件（/api/knowledge/upload）与并发 Agent 运行，验证锁保护与严格租户归属。
"""
from __future__ import annotations

import concurrent.futures
import time
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import login_limiter
from app.main import app
from app.services import rag_service
from app.services.hybrid_service import HybridIndex
from app.services.llm_service import LLMService


@pytest.fixture()
def concurrent_db_factory(tmp_path):
    """独立多连接池数据库（避免 conftest 的单连接 StaticPool 在多线程同时写时共用同一底层连接）。"""
    db_file = tmp_path / "concurrent_llmops.sqlite"
    eng = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30},
        poolclass=QueuePool,
        pool_size=16,
        max_overflow=24,
    )

    @event.listens_for(eng, "connect")
    def _set_sqlite_pragma(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=15000")
        cur.close()

    Base.metadata.create_all(bind=eng)
    TestingSession = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield lambda: TestClient(app)
    finally:
        app.dependency_overrides.clear()
        eng.dispose()


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_concurrent_multiuser_sse_and_rag_zero_crosstalk(concurrent_db_factory, monkeypatch):
    """4 个不同用户 × 每人 3 个并发流式 RAG 请求（共 12 路并发交错），验证零串号、零会话异常。"""
    login_limiter._buckets.clear()
    monkeypatch.setattr(settings, "RAG_SCORE_THRESHOLD", 0.50)

    setup_client = concurrent_db_factory()
    users = []
    private_doc_ids = {}
    for idx in range(4):
        r = setup_client.post(
            "/api/auth/register",
            json={
                "account": f"conc_user_{idx}@factory.cn",
                "password": "ConcPassword123",
                "display_name": f"并发员{idx}",
            },
        )
        assert r.status_code == 200, r.text
        tok = r.json()["access_token"]
        uid = r.json()["user"]["id"]
        kd = setup_client.post(
            "/api/knowledge",
            json={"title": f"SECRET_DOC_U{uid}", "content": f"专属密钥 SECRET_TOKEN_U{uid}"},
            headers=_hdr(tok),
        )
        assert kd.status_code == 200
        private_doc_ids[uid] = kd.json()["id"]
        users.append((uid, tok))

    # 让底层 mock 向量库同时返回全部 4 个用户的私有片段，检验高并发交错时 ContextVar + SQL 过滤绝不串给其他用户
    def interleaved_similarity_search(query, k=6, **kwargs):
        time.sleep(0.015)
        hits = []
        for uid, doc_id in private_doc_ids.items():
            m = MagicMock()
            m.metadata = {"id": doc_id, "title": f"SECRET_DOC_U{uid}", "chunk": 0, "owner_id": uid}
            m.page_content = f"专属密钥 SECRET_TOKEN_U{uid}"
            hits.append((m, 0.12))
        return hits

    def interleaved_chat_stream(self, query, **kwargs):
        for part in ["并发", "流式", "回复:"]:
            time.sleep(0.01)
            yield {"content": part}
        yield {
            "done": True,
            "answer": f"并发流式回复:{query[:40]}",
            "reasoning": "",
            "model_provider": "deepseek",
            "model_name": "deepseek-chat",
            "total_tokens": 18,
        }

    monkeypatch.setattr(rag_service.vectorstore, "similarity_search_with_score", interleaved_similarity_search)
    monkeypatch.setattr(LLMService, "chat_stream", interleaved_chat_stream)

    def worker(uid: int, tok: str, turn_no: int):
        local_client = concurrent_db_factory()
        conv_res = local_client.post("/api/conversations", headers=_hdr(tok))
        assert conv_res.status_code == 200
        cid = conv_res.json()["id"]

        resp = local_client.post(
            "/api/chat/stream",
            json={
                "query": f"查询我的专属密钥 round={turn_no}",
                "conversation_id": cid,
                "use_rag": True,
            },
            headers=_hdr(tok),
        )
        assert resp.status_code == 200
        text = resp.text
        assert f"SECRET_DOC_U{uid}" in text
        for other_uid, _ in users:
            if other_uid != uid:
                assert f"SECRET_DOC_U{other_uid}" not in text, f"User {uid} leaked User {other_uid} doc!"
        return uid

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        futures = [
            pool.submit(worker, uid, tok, turn)
            for turn in range(3)
            for (uid, tok) in users
        ]
        results = [f.result() for f in futures]

    assert len(results) == 12
    for uid, tok in users:
        convs = setup_client.get("/api/conversations", headers=_hdr(tok)).json()
        logs = setup_client.get("/api/logs", headers=_hdr(tok)).json()
        assert len(convs) == 3
        assert logs["total"] == 3


def test_concurrent_hybrid_bm25_search_and_invalidation_race(monkeypatch):
    """多线程高频并发检索与文档更新 invalidate() 竞态压测，确保零 NoneType 崩溃。"""
    idx = HybridIndex()
    monkeypatch.setattr(
        rag_service.vectorstore._collection,
        "get",
        lambda include=None: {
            "ids": ["1_0", "2_0"],
            "documents": ["注塑机 ZX-1200 加热圈故障", "空压机 GA-55 皮带更换"],
            "metadatas": [
                {"id": 1, "title": "手册1", "chunk": 0, "owner_id": 0},
                {"id": 2, "title": "手册2", "chunk": 0, "owner_id": 0},
            ],
            "embeddings": [[0.1] * 8, [0.2] * 8],
        },
    )

    errors: list[Exception] = []

    def reader():
        for _ in range(60):
            try:
                idx.bm25_search("ZX-1200 加热圈", k=3)
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

    def invalidator():
        for _ in range(40):
            try:
                idx.invalidate()
                time.sleep(0.001)
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        futs = [pool.submit(reader) for _ in range(8)] + [pool.submit(invalidator) for _ in range(2)]
        for f in futs:
            f.result()

    assert errors == []


def test_concurrent_async_knowledge_uploads_and_agent_runs(concurrent_db_factory, monkeypatch):
    """多用户同时上传知识库文件与并发执行 Agent，验证异步工作线程不死锁且租户数据零交叉。"""
    login_limiter._buckets.clear()
    monkeypatch.setattr(
        LLMService,
        "chat_with_tools",
        lambda self, messages, tools=None, **kw: (
            time.sleep(0.01)
            or {
                "content": "设备运行正常",
                "reasoning": "",
                "tool_calls": [],
                "total_tokens": 12,
            }
        ),
    )

    setup_client = concurrent_db_factory()
    users = []
    for i in range(4):
        r = setup_client.post(
            "/api/auth/register",
            json={"account": f"1380000110{i}", "password": "UploadPass123"},
        )
        assert r.status_code == 200
        users.append((r.json()["user"]["id"], r.json()["access_token"]))

    def upload_and_run(uid: int, tok: str):
        local_client = concurrent_db_factory()
        up = local_client.post(
            "/api/knowledge/upload",
            files={"file": (f"u{uid}_sop.txt", f"用户 {uid} 的操作规程正文".encode("utf-8"), "text/plain")},
            headers=_hdr(tok),
        )
        assert up.status_code == 200
        assert up.json()["user_id"] == uid

        ag = local_client.post(
            "/api/agent/run",
            json={"query": f"用户 {uid} 状态巡检"},
            headers=_hdr(tok),
        )
        assert ag.status_code == 200
        assert ag.json()["status"] == "completed"

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(upload_and_run, uid, tok) for uid, tok in users]
        for f in futs:
            f.result()

    for uid, tok in users:
        docs = setup_client.get("/api/knowledge", headers=_hdr(tok)).json()
        assert len(docs) == 1 and docs[0]["title"] == f"u{uid}_sop.txt"
        runs = setup_client.get("/api/agent/runs", headers=_hdr(tok)).json()
        assert runs["total"] == 1
