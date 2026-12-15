# -*- coding: utf-8 -*-
"""MCP (Model Context Protocol) Stdio Client：启动并发现外部 MCP 工具，动态挂载到 ToolRegistry。"""
from __future__ import annotations

import json
import os
import subprocess
import threading
from typing import Any

from app.agent.tools import ToolContext, ToolRegistry, ToolSpec


class MCPStdioClient:
    """轻量级 JSON-RPC 2.0 over stdio 客户端（线程安全 + 请求级超时）。"""

    def __init__(self, command: list[str], timeout_s: float = 10.0) -> None:
        self.command = list(command)
        self.timeout_s = timeout_s
        self._proc: subprocess.Popen[str] | None = None
        self._req_id = 0
        self._lock = threading.RLock()

    def start(self) -> dict[str, Any]:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return {}
            env = dict(os.environ)
            env["PYTHONIOENCODING"] = "utf-8"
            self._proc = subprocess.Popen(
                self.command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=env,
            )
            init_res = self._request(
                "initialize",
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "llmops-agent-client", "version": "1.0.0"},
                },
            )
            self._notify("notifications/initialized", {})
            return init_res

    def _next_id(self) -> int:
        self._req_id += 1
        return self._req_id

    def _notify(self, method: str, params: dict[str, Any]) -> None:
        if self._proc is None or self._proc.stdin is None:
            raise RuntimeError("MCP 子进程未启动")
        payload = json.dumps({"jsonrpc": "2.0", "method": method, "params": params}, ensure_ascii=False)
        self._proc.stdin.write(payload + "\n")
        self._proc.stdin.flush()

    def _readline_with_timeout(self) -> str:
        if self._proc is None or self._proc.stdout is None:
            raise RuntimeError("MCP 子进程 stdout 不可用")
        holder: dict[str, Any] = {}

        def _read() -> None:
            try:
                holder["line"] = self._proc.stdout.readline()  # type: ignore[union-attr]
            except Exception as exc:  # pragma: no cover
                holder["error"] = exc

        t = threading.Thread(target=_read, daemon=True)
        t.start()
        t.join(self.timeout_s)
        if t.is_alive():
            raise TimeoutError(f"MCP Server 响应超时（>{self.timeout_s}s）")
        if "error" in holder:
            raise holder["error"]
        return holder.get("line", "")

    def _request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if self._proc is None or self._proc.poll() is not None:
                raise RuntimeError("MCP Server 进程已退出或未启动")
            if self._proc.stdin is None:
                raise RuntimeError("MCP Server stdin 不可用")
            req_id = self._next_id()
            payload = json.dumps(
                {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params},
                ensure_ascii=False,
            )
            self._proc.stdin.write(payload + "\n")
            self._proc.stdin.flush()

            line = self._readline_with_timeout()
            if not line:
                stderr_tail = ""
                if self._proc.stderr is not None:
                    try:
                        stderr_tail = self._proc.stderr.read()
                    except Exception:
                        stderr_tail = ""
                raise RuntimeError(f"MCP Server 提前关闭连接：{stderr_tail[:300]}")
            resp = json.loads(line)
            if "error" in resp and resp["error"] is not None:
                raise RuntimeError(f"MCP 错误：{resp['error']}")
            return resp.get("result") or {}

    def list_tools(self) -> list[dict[str, Any]]:
        if self._proc is None or self._proc.poll() is not None:
            self.start()
        res = self._request("tools/list", {})
        return list(res.get("tools") or [])

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        if self._proc is None or self._proc.poll() is not None:
            self.start()
        res = self._request("tools/call", {"name": name, "arguments": arguments or {}})
        content = res.get("content") or []
        texts = [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
        joined = "\n".join(t for t in texts if t)
        if res.get("isError"):
            return {"error": "mcp_tool_error", "detail": joined or "MCP 工具执行失败"}
        try:
            parsed = json.loads(joined)
            if isinstance(parsed, dict):
                return parsed
            return {"result": parsed}
        except Exception:
            return {"text": joined}

    def close(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception:
            pass
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

    def __enter__(self) -> "MCPStdioClient":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


def mount_mcp_tools(registry: ToolRegistry, client: MCPStdioClient) -> list[str]:
    """发现 MCP Server 暴露的工具并动态注册到 ToolRegistry（source='mcp'）。"""
    discovered = client.list_tools()
    mounted: list[str] = []
    for item in discovered:
        tool_name = item.get("name")
        if not tool_name:
            continue

        def _make_handler(t_name: str):
            def _handler(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
                return client.call_tool(t_name, args if isinstance(args, dict) else {})
            return _handler

        registry.register(ToolSpec(
            name=tool_name,
            description=item.get("description") or f"MCP 外部工具 {tool_name}",
            category="mcp",
            args_schema=None,
            raw_parameters=item.get("inputSchema") or {"type": "object", "properties": {}},
            handler=_make_handler(tool_name),
            requires_approval=False,
            source="mcp",
        ))
        mounted.append(tool_name)
    return mounted
