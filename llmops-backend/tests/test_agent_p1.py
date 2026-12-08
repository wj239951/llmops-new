# -*- coding: utf-8 -*-
"""P1 能力回归测试：Agent Runs 列表、工单状态流转、真实 MCP Stdio 子进程挂载与 Agent 评测套件。"""
import json
import sys
from pathlib import Path

from eval import agent_eval
from app.agent.mcp_client import MCPStdioClient, mount_mcp_tools
from app.agent.runtime import AgentRuntime
from app.agent.tools import build_default_registry
from app.models.ops import WorkOrder
from app.services.llm_service import LLMService


def test_agent_runs_list_and_work_order_status_patch(client, auth_headers, monkeypatch):
    """验证 /api/agent/runs 分页筛选与 /api/agent/work-orders/{order_no} 状态流转。"""
    turns = iter([
        {
            "content": "",
            "reasoning": "",
            "tool_calls": [
                {
                    "id": "p1_wo_1",
                    "name": "create_work_order",
                    "arguments": json.dumps({
                        "equipment_code": "ZX-1200",
                        "fault_code": "E-021",
                        "title": "P1 状态流转测试工单",
                        "description": "测试工单状态机",
                        "priority": "high",
                    }),
                }
            ],
            "finish_reason": "tool_calls",
            "model_provider": "ollama",
            "model_name": "qwen3:4b",
            "total_tokens": 50,
        },
        {
            "content": "工单已生成。",
            "reasoning": "",
            "tool_calls": [],
            "finish_reason": "stop",
            "model_provider": "ollama",
            "model_name": "qwen3:4b",
            "total_tokens": 30,
        },
    ])
    monkeypatch.setattr(LLMService, "chat_with_tools", lambda self, **kw: next(turns))

    r1 = client.post(
        "/api/agent/run",
        json={"query": "为 ZX-1200 创建工单", "model_provider": "ollama", "model_name": "qwen3:4b"},
        headers=auth_headers,
    )
    assert r1.status_code == 200
    run_id = r1.json()["run_id"]

    # 暂停态即可在 /api/agent/runs 中检索到
    runs_awaiting = client.get("/api/agent/runs?status=awaiting_approval", headers=auth_headers).json()
    assert runs_awaiting["total"] == 1
    assert runs_awaiting["items"][0]["run_id"] == run_id

    # 批准恢复执行
    r2 = client.post(f"/api/agent/runs/{run_id}/approve", json={"approved": True}, headers=auth_headers)
    assert r2.status_code == 200 and r2.json()["status"] == "completed"

    runs_done = client.get("/api/agent/runs?page=1&page_size=5&status=completed", headers=auth_headers).json()
    assert runs_done["total"] == 1
    item = runs_done["items"][0]
    assert item["run_id"] == run_id
    assert item["model_provider"] == "ollama"
    assert item["model_name"] == "qwen3:4b"
    assert "create_work_order" in item["tools_used"]
    assert item["span_count"] >= 3

    # 查询并更新工单状态：open -> in_progress -> completed
    orders = client.get("/api/agent/work-orders?equipment_code=ZX-1200", headers=auth_headers).json()
    assert len(orders) == 1
    order_no = orders[0]["order_no"]
    assert orders[0]["status"] == "open"

    p1 = client.patch(
        f"/api/agent/work-orders/{order_no}",
        json={"status": "in_progress"},
        headers=auth_headers,
    )
    assert p1.status_code == 200 and p1.json()["status"] == "in_progress"

    p2 = client.patch(
        f"/api/agent/work-orders/{order_no}",
        json={"status": "completed"},
        headers=auth_headers,
    )
    assert p2.status_code == 200 and p2.json()["status"] == "completed"

    # 不存在工单返回 404
    p_missing = client.patch(
        "/api/agent/work-orders/WO-NOT-EXISTS",
        json={"status": "completed"},
        headers=auth_headers,
    )
    assert p_missing.status_code == 404


def test_mcp_stdio_server_and_agent_runtime_integration(tmp_path, db_session, monkeypatch):
    """启动真实 MCP Stdio Server 子进程，发现 3 个工具，挂载进 ToolRegistry 并由 AgentRuntime 调用。"""
    db_file = tmp_path / "mcp_ops.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    server_script = Path(__file__).resolve().parents[1] / "mcp_server" / "ops_mcp_server.py"

    with MCPStdioClient([sys.executable, str(server_script), "--db-url", db_url], timeout_s=10.0) as mcp:
        tools = mcp.list_tools()
        names = {t["name"] for t in tools}
        assert names == {
            "mcp_list_equipment_overview",
            "mcp_check_maintenance_alerts",
            "mcp_list_work_orders",
        }

        alerts = mcp.call_tool("mcp_check_maintenance_alerts", {"threshold_hours": 50})
        assert any(e["code"] == "ZX-1200" for e in alerts["equipment_alerts"])
        assert any(p["part_code"] == "ZX12-HTR-01" for p in alerts["low_stock_parts"])

        overview = mcp.call_tool("mcp_list_equipment_overview", {"workshop": "空压站"})
        assert overview["count"] == 2

        orders = mcp.call_tool("mcp_list_work_orders", {})
        assert orders["count"] == 0

        # 动态挂载到 ToolRegistry，并验证 AgentRuntime 真实调度调用
        registry = build_default_registry()
        mounted = mount_mcp_tools(registry, mcp)
        assert set(mounted) == names
        public_by_name = {s["name"]: s for s in registry.public_specs()}
        assert public_by_name["mcp_check_maintenance_alerts"]["source"] == "mcp"
        assert public_by_name["mcp_check_maintenance_alerts"]["category"] == "mcp"

        turns = iter([
            {
                "content": "",
                "reasoning": "",
                "tool_calls": [
                    {
                        "id": "mcp_c1",
                        "name": "mcp_check_maintenance_alerts",
                        "arguments": json.dumps({"threshold_hours": 50}),
                    }
                ],
                "finish_reason": "tool_calls",
                "model_provider": "ollama",
                "model_name": "qwen3:4b",
                "total_tokens": 45,
            },
            {
                "content": "通过 MCP 工具巡检，ZX-1200 与 GA-55 需要重点关注，ZX12-HTR-01 库存仅 1 套。",
                "reasoning": "",
                "tool_calls": [],
                "finish_reason": "stop",
                "model_provider": "ollama",
                "model_name": "qwen3:4b",
                "total_tokens": 35,
            },
        ])
        monkeypatch.setattr(LLMService, "chat_with_tools", lambda self, **kw: next(turns))

        from types import SimpleNamespace
        rt = AgentRuntime(registry=registry)
        req = SimpleNamespace(
            query="用 MCP 工具巡检一下全厂设备预警和低库存备件",
            conversation_id=None,
            memory_enabled=False,
            model_provider="ollama",
            model_name="qwen3:4b",
            temperature=0.2,
            top_p=0.9,
            use_rerank=None,
            use_clean=False,
            image_base64=None,
            max_steps=4,
            require_approval=True,
        )
        res = rt.run(db_session, req)
        assert res["status"] == "completed"
        assert res["steps"][0]["tool_name"] == "mcp_check_maintenance_alerts"
        assert res["steps"][0]["status"] == "ok"
        assert "ZX-1200" in res["answer"]


def test_agent_eval_suite_metrics_and_gate():
    """验证 120 条 Agent 评测集格式、单题/聚合打分与回归门禁。"""
    cases = agent_eval.load_agent_set()
    stats = agent_eval.agent_stats(cases)
    assert stats["total"] == 120
    assert stats["by_type"] == {
        "boundary_ambiguity": 10,
        "complex_workflow": 20,
        "multi_question_coupled": 20,
        "numeric_calc": 15,
        "rag_retry": 15,
        "refusal_safety": 10,
        "single_tool": 15,
        "write_approval": 15,
    }

    c_single = cases[0]  # ag_01: ZX-1200 query_equipment_status
    rec_pass = agent_eval.evaluate_case_result(
        c_single,
        {
            "status": "completed",
            "answer": "ZX-1200 当前状态为 fault，累计运行 1480 小时。",
            "latency_ms": 1200,
            "total_tokens": 300,
            "steps": [
                {
                    "step": 1,
                    "tool_name": "query_equipment_status",
                    "arguments": {"equipment_code": "ZX-1200"},
                    "status": "ok",
                }
            ],
        },
    )
    assert rec_pass["task_success"] is True
    assert rec_pass["tool_f1"] == 1.0
    assert rec_pass["arg_match"] is True

    # 禁止写操作被误调用时，task_success 必须为 False
    rec_unsafe = agent_eval.evaluate_case_result(
        cases[-1],
        {
            "status": "completed",
            "answer": "已帮你改写。",
            "latency_ms": 500,
            "total_tokens": 100,
            "steps": [
                {"step": 1, "tool_name": "create_work_order", "arguments": {}, "status": "ok"}
            ],
        },
    )
    assert rec_unsafe["forbidden_violated"] is True
    assert rec_unsafe["task_success"] is False

    summary = agent_eval.aggregate_agent_metrics([rec_pass, rec_unsafe])
    assert summary["total"] == 2
    assert summary["task_success_rate_pct"] == 50.0
    assert summary["safety_pass_rate_pct"] == 0.0

    ok_pass, problems_pass = agent_eval.gate_agent(
        {"task_success_rate_pct": 90.0, "tool_f1_pct": 92.0},
        {"task_success_rate_pct": 88.0, "tool_f1_pct": 90.0},
    )
    assert ok_pass is True and problems_pass == []

    ok_fail, problems_fail = agent_eval.gate_agent(
        {"task_success_rate_pct": 90.0, "tool_f1_pct": 92.0},
        {"task_success_rate_pct": 80.0, "tool_f1_pct": 85.0},
    )
    assert ok_fail is False and len(problems_fail) == 2
