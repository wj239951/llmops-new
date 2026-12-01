# -*- coding: utf-8 -*-
"""聊天接口回归测试（鉴权 + RAG 三态），LLM/RAG 全 mock，不碰 Ollama/Chroma/MySQL。"""
from app.core.config import settings
from app.models.prompt import Prompt
from app.services.chat_service import RETRIEVAL_ERROR_ANSWER
from app.services.llm_service import LLMService
from app.services.rag_service import RAGService, RetrievalFailed, RetrievedChunk

FAKE_RESULT = {
    "answer": "测试回答",
    "reasoning": "",
    "model_provider": "ollama",
    "model_name": "test-model",
    "total_tokens": 10,
}


def test_chat_requires_auth(client):
    r = client.post("/api/chat", json={"query": "你好"})
    assert r.status_code == 401


def test_chat_rejects_wrong_auth(client):
    r = client.post(
        "/api/chat",
        json={"query": "你好"},
        headers={"Authorization": "Bearer wrong"},
    )
    assert r.status_code == 401


def test_chat_no_hit_returns_canned_reply(client, auth_headers, monkeypatch):
    """无命中时不再调用模型，直接回固定话术（docs/17）。"""
    def _boom(*a, **kw):
        raise AssertionError("no_hit 不应调用模型")

    monkeypatch.setattr(LLMService, "chat", _boom)
    monkeypatch.setattr(RAGService, "search", lambda self, db, query, use_rerank=None, timing=None: [])

    r = client.post(
        "/api/chat",
        json={"query": "今天中午吃什么", "use_rag": True},
        headers=auth_headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == settings.RAG_NO_HIT_REPLY_TEXT
    assert body["rag_status"] == "no_hit"
    assert body["sources"] == []
    assert body["total_tokens"] == 0


def test_chat_no_hit_falls_back_to_model_when_canned_disabled(client, auth_headers, monkeypatch):
    """关掉固定话术后回到旧行为：把原问题交给模型。"""
    monkeypatch.setattr(settings, "RAG_NO_HIT_REPLY_ENABLED", False)
    monkeypatch.setattr(LLMService, "chat", lambda self, **kw: FAKE_RESULT)
    monkeypatch.setattr(RAGService, "search", lambda self, db, query, use_rerank=None, timing=None: [])

    r = client.post(
        "/api/chat",
        json={"query": "今天中午吃什么", "use_rag": True},
        headers=auth_headers,
    )
    body = r.json()
    assert body["answer"] == "测试回答"
    assert body["rag_status"] == "no_hit"


def test_chat_hit(client, auth_headers, monkeypatch):
    monkeypatch.setattr(LLMService, "chat", lambda self, **kw: FAKE_RESULT)
    monkeypatch.setattr(
        RAGService,
        "search",
        lambda self, db, query, use_rerank=None, timing=None: [RetrievedChunk(title="标题", content="内容", source=None, score=0.7)],
    )

    r = client.post(
        "/api/chat",
        json={"query": "润滑脂型号是什么", "use_rag": True},
        headers=auth_headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["rag_status"] == "hit"
    assert len(body["sources"]) == 1
    assert body["sources"][0]["title"] == "标题"
    assert body["sources"][0]["score"] == 0.7


def test_chat_weak_hit_when_top1_barely_passes(client, auth_headers, monkeypatch):
    """top1 只比阈值高一点点时不能报「命中」，必须降级为 weak_hit。

    这是 P0 那条「三条全错却显示命中」的可见性修复：闸门勉强过线的场景
    在 UI 上要能看出来，而不是和正常命中长得一样。
    """
    from app.core.config import settings

    barely = settings.RAG_SCORE_THRESHOLD + settings.RAG_WEAK_MARGIN / 2
    assert settings.RAG_SCORE_THRESHOLD <= barely < settings.RAG_SCORE_THRESHOLD + settings.RAG_WEAK_MARGIN
    monkeypatch.setattr(LLMService, "chat", lambda self, **kw: FAKE_RESULT)
    monkeypatch.setattr(
        RAGService,
        "search",
        lambda self, db, query, use_rerank=None, timing=None: [RetrievedChunk(title="标题", content="内容", source=None, score=barely)],
    )

    r = client.post(
        "/api/chat",
        json={"query": "氧气含量多少才算合格", "use_rag": True},
        headers=auth_headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["rag_status"] == "weak_hit"
    # 弱命中仍然把来源与分数交出来，让人能自己判断
    assert body["sources"][0]["score"] == barely


def test_chat_hit_boundary_is_inclusive(client, auth_headers, monkeypatch):
    """正好等于 阈值+余量 时应判 hit，避免边界抖动。"""
    from app.core.config import settings

    edge = settings.RAG_SCORE_THRESHOLD + settings.RAG_WEAK_MARGIN
    monkeypatch.setattr(LLMService, "chat", lambda self, **kw: FAKE_RESULT)
    monkeypatch.setattr(
        RAGService,
        "search",
        lambda self, db, query, use_rerank=None, timing=None: [RetrievedChunk(title="标题", content="内容", source=None, score=edge)],
    )
    r = client.post(
        "/api/chat",
        json={"query": "润滑脂", "use_rag": True},
        headers=auth_headers,
    )
    assert r.json()["rag_status"] == "hit"


def test_chat_retrieval_failure_is_not_no_hit(client, auth_headers, monkeypatch):
    """向量检索抛错时必须标成 error，不能复用无命中话术，也不能再去调模型。"""
    def _boom(*a, **kw):
        raise AssertionError("检索失败不应调用模型")

    monkeypatch.setattr(LLMService, "chat", _boom)
    monkeypatch.setattr(
        RAGService,
        "search",
        lambda self, db, query, use_rerank=None, timing=None: (_ for _ in ()).throw(
            RetrievalFailed("embedding down")
        ),
    )

    r = client.post(
        "/api/chat",
        json={"query": "润滑脂型号是什么", "use_rag": True},
        headers=auth_headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["rag_status"] == "error"
    assert body["answer"] == RETRIEVAL_ERROR_ANSWER
    assert body["answer"] != settings.RAG_NO_HIT_REPLY_TEXT
    assert "知识库里没有" not in body["answer"]
    assert "未检索到相关内容" not in body["answer"]
    assert "未命中" not in body["answer"]
    assert "未检索到相关内容" not in (body["reasoning"] or "")
    assert body["sources"] == []
    assert body["total_tokens"] == 0


def test_selected_prompt_supplies_model_and_sampling(client, auth_headers, db_session, monkeypatch):
    """选中模板后，模型提供商、模型名、temperature、top_p 都走模板，不让请求里的模型盖掉模板。"""
    captured = {}

    def _chat(self, **kw):
        captured.update(kw)
        return FAKE_RESULT

    monkeypatch.setattr(LLMService, "chat", _chat)
    db_session.add(Prompt(
        name="模板A",
        system_prompt="只回答设备问题",
        model_provider="ollama",
        model_name="deepseek-r1:7b",
        temperature=0.2,
        top_p=0.4,
    ))
    db_session.commit()
    prompt_id = db_session.query(Prompt).one().id

    r = client.post(
        "/api/chat",
        json={
            "query": "你好",
            "use_rag": False,
            "prompt_id": prompt_id,
            "model_provider": "deepseek",
            "model_name": "deepseek-chat",
            "temperature": 0.7,
            "top_p": 0.9,
        },
        headers=auth_headers,
    )
    assert r.status_code == 200
    assert captured["provider"] == "ollama"
    assert captured["model_name"] == "deepseek-r1:7b"
    assert captured["temperature"] == 0.2
    assert captured["top_p"] == 0.4
    assert captured["system_prompt"] == "只回答设备问题"
