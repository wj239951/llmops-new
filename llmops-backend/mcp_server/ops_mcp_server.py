# -*- coding: utf-8 -*-
"""独立 MCP (Model Context Protocol) Stdio Server：暴露工业设备运维只读查询工具。

协议：JSON-RPC 2.0 over stdio（每行一条 JSON 消息；所有日志仅输出到 sys.stderr，确保 stdout 纯净）。
启动：python mcp_server/ops_mcp_server.py [--db-url sqlite:///...]
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

# 确保以独立进程运行时也能导入 app.*
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

logging.basicConfig(
    stream=sys.stderr,
    level=logging.WARNING,
    format="[ops-mcp] %(levelname)s %(message)s",
)
logger = logging.getLogger("ops_mcp_server")

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# 确保模型注册到 Base.metadata（不触发 rag_service/chroma）
import app.models.ops  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.database import Base  # noqa: E402
from app.models.ops import Equipment, SparePart, WorkOrder, seed_default_ops_data  # noqa: E402

PROTOCOL_VERSION = "2024-11-05"

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "mcp_list_equipment_overview",
        "description": "（MCP）按车间或状态筛选工业设备台账总览，返回设备编号、运行工时与下次保养剩余工时。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workshop": {"type": "string", "description": "可选：车间名称关键字"},
                "status": {"type": "string", "description": "可选：设备状态 running / fault / maintenance"},
            },
        },
    },
    {
        "name": "mcp_check_maintenance_alerts",
        "description": "（MCP）巡检预警汇总：列出处于故障/停机保养、剩余保养工时低于阈值（默认 50h）的设备以及低库存备件。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "threshold_hours": {
                    "type": "integer",
                    "default": 50,
                    "description": "剩余保养工时预警阈值（小时），默认 50",
                },
            },
        },
    },
    {
        "name": "mcp_list_work_orders",
        "description": "（MCP）查询检修工单台账，可按设备编号和工单状态筛选。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "equipment_code": {"type": "string", "description": "可选：设备编号，如 ZX-1200"},
                "status": {"type": "string", "description": "可选：工单状态 open / in_progress / completed / cancelled"},
            },
        },
    },
]


def _make_session_factory(db_url: str):
    connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
    engine = create_engine(db_url, pool_pre_ping=True, connect_args=connect_args)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    with Session() as db:
        if db.query(Equipment.id).count() == 0:
            seed_default_ops_data(db)
    return Session


def _handle_tool_call(Session, name: str, args: dict[str, Any]) -> dict[str, Any]:
    with Session() as db:
        if name == "mcp_list_equipment_overview":
            q = db.query(Equipment)
            if args.get("workshop"):
                q = q.filter(Equipment.workshop.ilike(f"%{str(args['workshop']).strip()}%"))
            if args.get("status"):
                q = q.filter(Equipment.status == str(args["status"]).strip())
            rows = q.order_by(Equipment.id.asc()).all()
            return {
                "count": len(rows),
                "equipments": [
                    {
                        "code": e.code,
                        "name": e.name,
                        "workshop": e.workshop,
                        "status": e.status,
                        "running_hours": e.running_hours,
                        "hours_until_next_maintenance": e.maintenance_interval_hours - (e.running_hours - e.last_maintenance_hours),
                    }
                    for e in rows
                ],
            }

        if name == "mcp_check_maintenance_alerts":
            threshold = int(args.get("threshold_hours") if args.get("threshold_hours") is not None else 50)
            eq_alerts = []
            for e in db.query(Equipment).order_by(Equipment.id.asc()).all():
                remaining = e.maintenance_interval_hours - (e.running_hours - e.last_maintenance_hours)
                if e.status in ("fault", "maintenance") or remaining <= threshold:
                    eq_alerts.append({
                        "code": e.code,
                        "name": e.name,
                        "workshop": e.workshop,
                        "status": e.status,
                        "hours_until_next_maintenance": remaining,
                    })
            low_parts = [
                {
                    "part_code": p.part_code,
                    "name": p.name,
                    "equipment_code": p.equipment_code,
                    "stock_qty": p.stock_qty,
                    "min_stock_qty": p.min_stock_qty,
                    "location": p.location,
                }
                for p in db.query(SparePart).filter(SparePart.stock_qty <= SparePart.min_stock_qty).all()
            ]
            return {
                "threshold_hours": threshold,
                "equipment_alerts": eq_alerts,
                "low_stock_parts": low_parts,
            }

        if name == "mcp_list_work_orders":
            q = db.query(WorkOrder)
            if args.get("equipment_code"):
                q = q.filter(WorkOrder.equipment_code == str(args["equipment_code"]).strip())
            if args.get("status"):
                q = q.filter(WorkOrder.status == str(args["status"]).strip())
            orders = q.order_by(WorkOrder.id.desc()).limit(20).all()
            return {
                "count": len(orders),
                "work_orders": [
                    {
                        "order_no": o.order_no,
                        "equipment_code": o.equipment_code,
                        "fault_code": o.fault_code,
                        "title": o.title,
                        "priority": o.priority,
                        "status": o.status,
                        "approved_by": o.approved_by,
                    }
                    for o in orders
                ],
            }

        raise ValueError(f"未知 MCP 工具：{name}")


def _write_response(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def serve_stdio(Session) -> None:
    # 强制 UTF-8，避免 Windows 默认编码导致中文 JSON 失败
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req_id: Any = None
        try:
            msg = json.loads(line)
            req_id = msg.get("id")
            method = msg.get("method", "")
            params = msg.get("params") or {}

            # notification 没有 id，不需要响应
            if method.startswith("notifications/"):
                continue

            if method == "initialize":
                _write_response({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": PROTOCOL_VERSION,
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "industrial-ops-mcp", "version": "1.0.0"},
                    },
                })
            elif method == "ping":
                _write_response({"jsonrpc": "2.0", "id": req_id, "result": {}})
            elif method == "tools/list":
                _write_response({"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}})
            elif method == "tools/call":
                tool_name = params.get("name", "")
                tool_args = params.get("arguments") or {}
                try:
                    data = _handle_tool_call(Session, tool_name, tool_args)
                    _write_response({
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                            "isError": False,
                        },
                    })
                except Exception as exc:
                    _write_response({
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps({"error": str(exc)}, ensure_ascii=False)}],
                            "isError": True,
                        },
                    })
            else:
                _write_response({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                })
        except Exception as exc:
            logger.warning("处理 MCP 请求异常：%s", exc)
            if req_id is not None:
                _write_response({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32603, "message": str(exc)},
                })


def main() -> None:
    parser = argparse.ArgumentParser(description="Industrial Ops MCP Stdio Server")
    parser.add_argument("--db-url", default=None, help="Override SQLAlchemy database URL")
    args = parser.parse_args()
    db_url = args.db_url or settings.SQLALCHEMY_DATABASE_URL
    Session = _make_session_factory(db_url)
    serve_stdio(Session)


if __name__ == "__main__":
    main()
