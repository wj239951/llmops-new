# -*- coding: utf-8 -*-
"""Agent 工作流与 HITL 审批恢复时序图。"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def render() -> Path:
    W, H = 186, 148
    fig, ax = plt.subplots(figsize=(22, 17), dpi=110)
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")

    PARTS = [
        ("浏览器\nChat Studio", 16, "#4A78B5"),
        ("FastAPI\n/api/agent", 40, "#3F8A55"),
        ("AgentRuntime\nReAct 编排", 66, "#D46B08"),
        ("LLM\ntool_calls", 92, "#B4514F"),
        ("只读工具\nRAG/台账/备件/AST", 120, "#7A54B0"),
        ("写工具\ncreate_work_order", 148, "#C43B3B"),
        ("MySQL\nCheckpoint/Trace/WO", 172, "#2E8A9A"),
    ]
    TOP, BOTTOM = 31, 126
    for name, x, color in PARTS:
        ax.add_patch(FancyBboxPatch((x - 10, 19), 20, 9.5, boxstyle="round,pad=0,rounding_size=1.0",
                                    facecolor=color, edgecolor=color, zorder=2))
        ax.text(x, 23.8, name, ha="center", va="center", fontsize=9.1, color="white", fontweight="bold", zorder=3)
        ax.plot([x, x], [TOP - 2, BOTTOM], color="#C5C9D0", linewidth=1.1, linestyle=(0, (4, 3)), zorder=0)

    ax.text(W / 2, 6.2, "运维 Agent 多步工具编排与 HITL 人工审批时序", ha="center", fontsize=18,
            fontweight="bold", color="#141414")
    ax.text(W / 2, 12.2, "SSE 事件流：step → tool_call → tool_result → approval_required（暂停）→ /approve/stream（恢复）→ reasoning/delta → done",
            ha="center", fontsize=10.0, color="#666666")

    def msg(y: float, x0: float, x1: float, text: str, ls: str = "-", color: str = "#3B3F46", note: str = "") -> None:
        ax.add_patch(FancyArrowPatch((x0, y), (x1, y), arrowstyle="-|>", mutation_scale=13,
                                     linewidth=1.4, color=color, linestyle=ls, shrinkA=0, shrinkB=0, zorder=3))
        mid = (x0 + x1) / 2
        ax.text(mid, y - 1.7, text, ha="center", va="bottom", fontsize=8.6, color="#222222",
                bbox=dict(boxstyle="round,pad=0.14", facecolor="white", edgecolor="none", alpha=0.88), zorder=4)
        if note:
            ax.text(max(x0, x1) + 1.5, y + 0.2, note, ha="left", va="center", fontsize=8.0, color="#7a7a7a", zorder=4)

    def step_badge(y: float, n: int, label: str) -> None:
        ax.text(2.6, y, f"{n}", ha="center", va="center", fontsize=8.8, color="#fff",
                bbox=dict(boxstyle="circle,pad=0.22", facecolor="#4A5568", edgecolor="none"), zorder=4)
        ax.text(5.2, y, label, ha="left", va="center", fontsize=8.3, color="#666666", zorder=4)

    # HITL 暂停分隔高亮带
    ax.add_patch(FancyBboxPatch((12.8, 76.5), 165.2, 23.5, boxstyle="round,pad=0,rounding_size=0.8",
                                linewidth=1.1, edgecolor="#E0A86E", facecolor="#FFF9F0", linestyle="--", zorder=1))
    ax.text(14.5, 79.4, "【HITL 审批断点域】高危写操作不直接落库；前端展示确认卡片，支持批准 / 修改参数 / 驳回",
            fontsize=8.6, fontweight="bold", color="#AD4E00", zorder=2)

    rows = [
        (35, 1, "发起", 16, 40, "POST /api/agent/stream {query, require_approval=true}", "-", "#3B3F46"),
        (42, 2, "预处理", 40, 66, "清洗/OCR + 加载 5 内置工具 & MCP Schema", "-", "#3B3F46"),
        (49, 3, "规划", 66, 92, "携带工具 Schema 请求原生 tool_calls", "-", "#B4514F"),
        (56, 4, "只读执行", 66, 120, "Pydantic 校验 + 防循环护栏 -> 查台账 / 备件 / RAG 改写重试", "-", "#7A54B0"),
        (63, 5, "回传观测", 120, 66, "返回 JSON 结果 & 步级耗时 -> 推送 tool_result SSE", "--", "#7A54B0"),
        (70, 6, "再决策", 66, 92, "观察结果继续推理，模型发起 create_work_order", "-", "#B4514F"),
        (85, 7, "挂起落盘", 66, 172, "拦截写操作 -> 保存 agent_checkpoints (awaiting_approval)", "-", "#C43B3B"),
        (91, 8, "审批卡片", 66, 16, "推送 approval_required SSE 暂停执行，等待运维人员确认", "--", "#D46B08"),
        (97, 9, "人工恢复", 16, 40, "POST /agent/runs/{id}/approve/stream", "-", "#3F8A55"),
        (105, 10, "写入工单", 66, 148, "审批通过 -> 执行 create_work_order 写入 ops_work_orders", "-", "#C43B3B"),
        (112, 11, "汇总生成", 92, 16, "LLM 基于工单号汇总结论 -> 增量推送 reasoning / delta SSE", "-", "#B4514F"),
        (119, 12, "审计闭环", 66, 172, "保存 agent_traces (Span 链路) + llm_chat_logs -> 推送 done", "--", "#2E8A9A"),
    ]
    for y, n, label, x0, x1, text, ls, color in rows:
        step_badge(y, n, label)
        msg(y, x0, x1, text, ls=ls, color=color)

    notes = [
        ("Agentic RAG 容错", "search_knowledge_base 返回 no_hit / weak_hit 时附带改写提示，支持 Agent 提取型号/故障码重写 query 重试。"),
        ("护栏防死循环", "同一工具+完全相同参数第 1 次触发 guardrail 警告，第 2 次直接阻断循环并强制进入答案汇总。"),
        ("审批可改参可驳回", "批准前可编辑工单 priority/fault_code；若人工驳回，运行时将拒批原因作为 tool observation 回传 LLM 收尾。"),
        ("全链路可观测", "前端「运行日志 → Agent 轨迹」按 run_id 展示每步 llm / tool / guardrail / approval Span 与工单状态流转。"),
    ]
    ax.text(4, 130.5, "关键设计要点", fontsize=11.0, fontweight="bold", color="#222222")
    for i, (k, v) in enumerate(notes):
        ax.text(4, 135.2 + i * 3.3, f"· {k}：{v}", fontsize=8.7, color="#4A4A4A")

    out = Path(__file__).resolve().parent / "Agent工作流与审批时序图.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("saved:", out)
    return out


if __name__ == "__main__":
    render()
