# -*- coding: utf-8 -*-
"""多用户注册登录（邮箱/手机号）与全链路跨租户数据隔离专项测试。"""
from unittest.mock import MagicMock

from app.core.config import settings
from app.core.security import login_limiter
from app.models.knowledge import KnowledgeDocument
from app.models.prompt import Prompt
from app.services import rag_service
from app.services.hybrid_service import BM25Index, HybridDoc
from app.services.llm_service import LLMService
from app.services.rag_service import RAGService


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register_user(client, account: str, password: str = "Pass123456", display_name: str | None = None):
    payload = {"account": account, "password": password}
    if display_name is not None:
        payload["display_name"] = display_name
    resp = client.post("/api/auth/register", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    return body["access_token"], body["user"]


def test_email_and_phone_registration_login_and_normalization(client):
    login_limiter._buckets.clear()

    # 1. 邮箱大小写归一化注册与登录
    tok_a, user_a = _register_user(client, "  Alice.Ops@Example.COM ", "Secret123!", "车间主任Alice")
    assert user_a["email"] == "alice.ops@example.com"
    assert user_a["phone"] is None
    assert user_a["display_name"] == "车间主任Alice"

    # 重复注册返回 409
    dup = client.post("/api/auth/register", json={"account": "alice.ops@example.com", "password": "Secret123!"})
    assert dup.status_code == 409

    # 小写/大写均可登录
    login_a = client.post("/api/auth/login", json={"account": "ALICE.OPS@example.com", "password": "Secret123!"})
    assert login_a.status_code == 200
    assert login_a.json()["user"]["id"] == user_a["id"]

    # 2. 手机号带 +86 与分隔符注册，纯 11 位手机号直接登录
    tok_b, user_b = _register_user(client, "+86 138-0013-8000", "PhonePass88")
    assert user_b["phone"] == "13800138000"
    assert user_b["masked_account"] == "138****8000"

    login_b = client.post("/api/auth/login", json={"account": "13800138000", "password": "PhonePass88"})
    assert login_b.status_code == 200
    assert login_b.json()["user"]["id"] == user_b["id"]

    # 3. /api/auth/me 身份独立
    me_a = client.get("/api/auth/me", headers=_auth_header(tok_a))
    me_b = client.get("/api/auth/me", headers=_auth_header(tok_b))
    assert me_a.status_code == 200 and me_a.json()["id"] == user_a["id"]
    assert me_b.status_code == 200 and me_b.json()["id"] == user_b["id"]

    # 4. 格式与密码长度校验
    bad_acc = client.post("/api/auth/register", json={"account": "not-an-email-or-phone", "password": "Secret123!"})
    assert bad_acc.status_code == 400
    bad_pwd = client.post("/api/auth/register", json={"account": "13912345678", "password": "123"})
    assert bad_pwd.status_code == 400


def test_token_revocation_on_password_change_and_logout_all(client):
    login_limiter._buckets.clear()
    old_tok, _ = _register_user(client, "13711112222", "OldPass123")

    # 修改密码后，旧令牌必须立即 401，新令牌可用
    chg = client.post(
        "/api/auth/change-password",
        json={"old_password": "OldPass123", "new_password": "NewPass456"},
        headers=_auth_header(old_tok),
    )
    assert chg.status_code == 200
    new_tok = chg.json()["access_token"]

    assert client.get("/api/auth/me", headers=_auth_header(old_tok)).status_code == 401
    assert client.get("/api/auth/me", headers=_auth_header(new_tok)).status_code == 200

    # 全局退出所有设备后，当前令牌也立即失效
    out = client.post("/api/auth/logout-all", headers=_auth_header(new_tok))
    assert out.status_code == 200
    assert client.get("/api/auth/me", headers=_auth_header(new_tok)).status_code == 401


def test_conversations_chat_and_logs_strict_isolation(client, monkeypatch):
    login_limiter._buckets.clear()
    monkeypatch.setattr(
        LLMService,
        "chat",
        lambda self, **kw: {
            "answer": "测试回复",
            "reasoning": None,
            "model_provider": "deepseek",
            "model_name": "deepseek-chat",
            "total_tokens": 42,
        },
    )

    tok_a, _ = _register_user(client, "user_a@factory.cn")
    tok_b, _ = _register_user(client, "13688889999")

    # A 创建会话并发起对话
    conv_resp = client.post("/api/conversations", headers=_auth_header(tok_a))
    assert conv_resp.status_code == 200
    conv_a_id = conv_resp.json()["id"]

    chat_resp = client.post(
        "/api/chat",
        json={"query": "A的私密设备问题", "conversation_id": conv_a_id, "use_rag": False},
        headers=_auth_header(tok_a),
    )
    assert chat_resp.status_code == 200

    # B 的会话列表与运行日志必须完全为空
    assert client.get("/api/conversations", headers=_auth_header(tok_b)).json() == []
    assert client.get("/api/logs", headers=_auth_header(tok_b)).json()["total"] == 0
    assert client.get("/api/logs", headers=_auth_header(tok_a)).json()["total"] == 1

    # B 尝试读取、删除或向 A 的 conversation_id 发消息（同步与流式）均被 403 拦截
    assert client.get(f"/api/conversations/{conv_a_id}/messages", headers=_auth_header(tok_b)).status_code == 403
    assert client.delete(f"/api/conversations/{conv_a_id}", headers=_auth_header(tok_b)).status_code == 403
    hijack_chat = client.post(
        "/api/chat",
        json={"query": "窃取上下文", "conversation_id": conv_a_id, "use_rag": False},
        headers=_auth_header(tok_b),
    )
    assert hijack_chat.status_code == 403
    hijack_stream = client.post(
        "/api/chat/stream",
        json={"query": "流式窃取上下文", "conversation_id": conv_a_id, "use_rag": False},
        headers=_auth_header(tok_b),
    )
    assert hijack_stream.status_code == 403


def test_prompts_shared_readonly_and_same_name_private_isolation(client, db_session):
    login_limiter._buckets.clear()
    # 预置一条系统公共 Prompt（user_id=None）
    sys_prompt = Prompt(
        user_id=None,
        name="系统标准运维模板",
        system_prompt="你是系统公共助手",
        model_provider="deepseek",
    )
    db_session.add(sys_prompt)
    db_session.commit()
    db_session.refresh(sys_prompt)

    tok_a, _ = _register_user(client, "prompt_a@factory.cn")
    tok_b, _ = _register_user(client, "13500001111")

    # A 和 B 可以各自创建同名私有 Prompt，互不冲突
    pa = client.post(
        "/api/prompts",
        json={"name": "车间专属助手", "system_prompt": "A的提示词", "model_provider": "deepseek"},
        headers=_auth_header(tok_a),
    )
    pb = client.post(
        "/api/prompts",
        json={"name": "车间专属助手", "system_prompt": "B的提示词", "model_provider": "deepseek"},
        headers=_auth_header(tok_b),
    )
    assert pa.status_code == 200 and pa.json()["is_system"] is False
    assert pb.status_code == 200 and pb.json()["is_system"] is False

    # 各自只能看到「自己的私有模板 + 系统公共模板」
    list_a = client.get("/api/prompts", headers=_auth_header(tok_a)).json()
    list_b = client.get("/api/prompts", headers=_auth_header(tok_b)).json()
    assert {p["system_prompt"] for p in list_a} == {"A的提示词", "你是系统公共助手"}
    assert {p["system_prompt"] for p in list_b} == {"B的提示词", "你是系统公共助手"}

    # 普通用户禁止修改或删除系统公共模板（403），也无法修改或删除他人私有模板（404）
    assert client.delete(f"/api/prompts/{sys_prompt.id}", headers=_auth_header(tok_a)).status_code == 403
    assert client.put(
        f"/api/prompts/{sys_prompt.id}",
        json={"name": "篡改公共"},
        headers=_auth_header(tok_a),
    ).status_code == 403
    assert client.delete(f"/api/prompts/{pa.json()['id']}", headers=_auth_header(tok_b)).status_code == 404


def test_knowledge_and_rag_vector_bm25_tenant_isolation(client, db_session, monkeypatch):
    login_limiter._buckets.clear()
    monkeypatch.setattr(settings, "RAG_SCORE_THRESHOLD", 0.50)

    # 系统公共文档（user_id=None）
    pub_doc = KnowledgeDocument(user_id=None, title="公共安全规程", content="受限空间氧含量19.5%-21%")
    db_session.add(pub_doc)
    db_session.commit()
    db_session.refresh(pub_doc)

    tok_a, user_a = _register_user(client, "kb_a@factory.cn")
    tok_b, user_b = _register_user(client, "13322223333")

    # A 上传私有文档
    ka = client.post(
        "/api/knowledge",
        json={"title": "A车间机密工艺", "content": "配方代号 ALPHA-999 专用于一号车间"},
        headers=_auth_header(tok_a),
    )
    assert ka.status_code == 200
    doc_a_id = ka.json()["id"]
    assert ka.json()["is_system"] is False

    # B 的文档列表只能看到公共文档，看不到 A 的私有文档
    kb_list_b = client.get("/api/knowledge/paged", headers=_auth_header(tok_b)).json()
    assert [d["title"] for d in kb_list_b["items"]] == ["公共安全规程"]

    # B 不能删除公共文档（403），也不能删除 A 的私有文档（404）
    assert client.delete(f"/api/knowledge/{pub_doc.id}", headers=_auth_header(tok_b)).status_code == 403
    assert client.delete(f"/api/knowledge/{doc_a_id}", headers=_auth_header(tok_b)).status_code == 404

    # 向量检索：即使底层 Chroma 返回了公共片段 + A 的私有片段，B 检索时也绝不会命中 A 的私有片段
    def fake_hit(doc_id, text, dist):
        m = MagicMock()
        m.metadata = {"id": doc_id, "title": "t", "chunk": 0}
        m.page_content = text
        return m, dist

    monkeypatch.setattr(
        rag_service.vectorstore,
        "similarity_search_with_score",
        MagicMock(return_value=[
            fake_hit(doc_a_id, "配方代号 ALPHA-999 专用于一号车间", 0.15),
            fake_hit(pub_doc.id, "受限空间氧含量19.5%-21%", 0.25),
        ]),
    )
    svc = RAGService()
    hits_for_a = svc.search(db_session, "ALPHA-999 规程", user_id=user_a["id"])
    hits_for_b = svc.search(db_session, "ALPHA-999 规程", user_id=user_b["id"])
    assert [h.title for h in hits_for_a] == ["A车间机密工艺", "公共安全规程"]
    assert [h.title for h in hits_for_b] == ["公共安全规程"]

    # BM25 稀疏索引同样严格按 owner_id 过滤
    bm25 = BM25Index([
        HybridDoc("v1", pub_doc.id, "公共", 0, "ALPHA-999 公共对照", owner_id=0),
        HybridDoc("v2", doc_a_id, "A机密", 0, "ALPHA-999 A车间机密工艺", owner_id=user_a["id"]),
    ])
    assert len(bm25.search("ALPHA-999", k=5, user_id=user_a["id"])) == 2
    b_bm25 = bm25.search("ALPHA-999", k=5, user_id=user_b["id"])
    assert len(b_bm25) == 1 and b_bm25[0][0].doc_id == pub_doc.id


def test_agent_hitl_approval_runs_and_work_orders_isolation(client, monkeypatch):
    login_limiter._buckets.clear()
    tok_a, _ = _register_user(client, "ops_a@factory.cn")
    tok_b, _ = _register_user(client, "13166667777")

    calls = {"n": 0}

    def fake_chat_with_tools(self, messages, tools=None, **kw):
        calls["n"] += 1
        if tools:
            return {
                "content": "",
                "reasoning": "准备创建工单",
                "tool_calls": [
                    {
                        "id": "call_wo_1",
                        "name": "create_work_order",
                        "arguments": '{"equipment_code":"ZX-1200","title":"A的加热圈更换","description":"热电偶告警核查","fault_code":"E-021","priority":"high"}',
                    }
                ],
                "total_tokens": 30,
            }
        return {
            "content": "工单已审批创建完成。",
            "reasoning": "",
            "tool_calls": [],
            "total_tokens": 20,
        }

    monkeypatch.setattr(LLMService, "chat_with_tools", fake_chat_with_tools)

    # A 发起 Agent 运行，停在 awaiting_approval
    run_resp = client.post(
        "/api/agent/run",
        json={"query": "请直接给 ZX-1200 创建检修工单", "require_approval": True},
        headers=_auth_header(tok_a),
    )
    assert run_resp.status_code == 200
    run_id = run_resp.json()["run_id"]
    assert run_resp.json()["status"] == "awaiting_approval"

    # B 看不到 A 的运行记录，也无权审批 A 的工单（返回 404）
    assert client.get("/api/agent/runs", headers=_auth_header(tok_b)).json()["total"] == 0
    hijack_approve = client.post(
        f"/api/agent/runs/{run_id}/approve",
        json={"approved": True},
        headers=_auth_header(tok_b),
    )
    assert hijack_approve.status_code == 404

    # A 自己批准执行，工单成功落库且仅对 A 可见
    ok_approve = client.post(
        f"/api/agent/runs/{run_id}/approve",
        json={"approved": True, "comment": "主任确认"},
        headers=_auth_header(tok_a),
    )
    assert ok_approve.status_code == 200
    assert ok_approve.json()["status"] == "completed"

    wos_a = client.get("/api/agent/work-orders", headers=_auth_header(tok_a)).json()
    wos_b = client.get("/api/agent/work-orders", headers=_auth_header(tok_b)).json()
    assert len(wos_a) == 1
    assert wos_b == []
    order_no = wos_a[0]["order_no"]
    assert client.patch(
        f"/api/agent/work-orders/{order_no}",
        json={"status": "completed"},
        headers=_auth_header(tok_b),
    ).status_code == 404
