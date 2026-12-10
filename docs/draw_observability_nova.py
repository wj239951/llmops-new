# -*- coding: utf-8 -*-
"""前端双界面（经典 / Nova 智控台）、SSE 双轨事件流与全链路观测架构图。"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def render() -> Path:
    W, H = 192, 132
    fig, ax = plt.subplots(figsize=(22, 15), dpi=110)
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")

    ax.text(W / 2, 6.0, "全链路可观测与 Nova 双界面流式架构", ha="center", fontsize=18.5,
            fontweight="bold", color="#141414")
    ax.text(W / 2, 11.8, "右上角「经典 / Nova」无损切换 · Chat/Agent 双轨 SSE 流式推送 · 实时链路洞察（TTFT/吞吐/阶段耗时）与 /dashboard 运维看板",
            ha="center", fontsize=10.0, color="#666666")

    def card(x, y, w, h, title, body, fc, ec, tc="#1A1A1A", lw=1.4):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.1",
                                    facecolor=fc, edgecolor=ec, linewidth=lw, zorder=2))
        ax.text(x + w / 2, y + 3.5, title, ha="center", va="center", fontsize=9.8,
                fontweight="bold", color=tc, zorder=3)
        ax.text(x + w / 2, y + (h + 4.4) / 2, body, ha="center", va="center", fontsize=8.2,
                color="#333333", linespacing=1.45, zorder=3)

    def arrow(x0, y0, x1, y1, color="#4A5568", label="", lx=None, ly=None, ls="-"):
        ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=12,
                                     linewidth=1.5, color=color, linestyle=ls, shrinkA=0, shrinkB=0, zorder=4))
        if label:
            tx = (x0 + x1) / 2 if lx is None else lx
            ty = (y0 + y1) / 2 if ly is None else ly
            ax.text(tx, ty, label, ha="center", va="center", fontsize=8.0, color=color, fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.16", facecolor="white", edgecolor="none", alpha=0.92), zorder=5)

    # ── 左栏：前端双壳架构 ──────────────────────────────────────────
    ax.add_patch(FancyBboxPatch((6, 17), 56, 104, boxstyle="round,pad=0,rounding_size=1.5",
                                facecolor="#F3F6FB", edgecolor="#7B9ED4", linewidth=1.4, zorder=1))
    ax.text(9.0, 20.8, "1. 前端双界面架构（Vue 3 + TS）", fontsize=10.2, fontweight="bold", color="#244B82", zorder=2)

    card(9.5, 24.5, 49, 13.5, "UiModeSwitch（右上角自由切换）",
         "偏好持久化 localStorage（classic / nova）\n共享 Vue Router · Axios · Bearer 鉴权 · SSE 客户端",
         "#FFFFFF", "#4A78B5", "#244B82")

    card(9.5, 41.5, 49, 24.0, "经典模式（Classic · 浅色）",
         "ChatStudio.vue：单轮 RAG / Agent 对话\nPromptManager.vue：Prompt 模板 CRUD\nKnowledgeBase.vue：上传/切块/检索管理\nrunlogs.vue：调用日志 · Agent 轨迹 · 工单台账",
         "#FFFFFF", "#94A3B8", "#334155")

    card(9.5, 69.0, 49, 48.0, "Nova 工业智控台（Nova · 深色）",
         "NovaShell.vue：顶栏导航 + 暗色 Element Plus 变量\n\n"
         "NovaChat.vue：会话侧栏 · rAF 平滑流式渲染\n"
         "· Markdown / 思考链折叠 / 引用角标联动 / 内联 HITL\n\n"
         "InsightPanel.vue（右侧实时链路洞察）：\n"
         "· TTFT / 吞吐火花线 / 节点图 / 耗时瀑布 / 命中分\n\n"
         "NovaDashboard.vue（/dashboard 运维看板）：\n"
         "· KPI / P95 趋势 / 成功率环 / 阶段耗时 / 热力图",
         "#EEF2FF", "#4F46E5", "#312E81", lw=1.6)

    arrow(34, 38.0, 34, 41.5, "#4A78B5")

    # ── 中栏：SSE 双轨流式协议与回退 ─────────────────────────────────
    ax.add_patch(FancyBboxPatch((68, 17), 56, 104, boxstyle="round,pad=0,rounding_size=1.5",
                                facecolor="#FFF9F2", edgecolor="#E0A566", linewidth=1.4, zorder=1))
    ax.text(71.0, 20.8, "2. SSE 双轨流式协议（text/event-stream）", fontsize=10.2, fontweight="bold", color="#9A4A00", zorder=2)

    card(71.5, 25.0, 49, 34.0, "轨 A：RAG 对话流（/api/chat/stream）",
         "1) status：preparing → retrieving → generating\n"
         "2) meta：model · rag_status · score_mode · sources\n"
         "3) reasoning：思维链增量分片（折叠展示）\n"
         "4) delta：回答正文增量分片（rAF 平滑上屏）\n"
         "5) done：first_token_ms · latency_ms · timings\n"
         "※ 首包前网络/流异常自动降级 /api/chat 非流式",
         "#FFFFFF", "#D46B08", "#9A4A00")

    card(71.5, 63.0, 49, 36.0, "轨 B：Agent 流（/api/agent/stream）",
         "1) status / meta：run_id · 清洗/OCR 元信息\n"
         "2) step：第 N 步 ReAct 思考进度\n"
         "3) tool_call / tool_result：工具入参、耗时与摘要\n"
         "4) approval_required：写操作暂停弹出 HITL 卡片\n"
         "   -> 批准/改参/驳回 -> /approve/stream 续流\n"
         "5) reasoning / delta / done：汇总与轨迹落盘",
         "#FFFFFF", "#C43B3B", "#9B2226")

    card(71.5, 103.0, 49, 14.0, "实时客户端指标采集（前端）",
         "统计首字时间 TTFT、字符/秒吞吐火花线\n与后端 timings 对齐渲染 InsightPanel 瀑布图",
         "#FFFDF7", "#D49B38", "#8A5600")

    # ── 右栏：后端观测数据沉淀与消费 ─────────────────────────────────
    ax.add_patch(FancyBboxPatch((130, 17), 56, 104, boxstyle="round,pad=0,rounding_size=1.5",
                                facecolor="#F2FAF7", edgecolor="#6DB89B", linewidth=1.4, zorder=1))
    ax.text(133.0, 20.8, "3. 后端观测落库与多维消费", fontsize=10.2, fontweight="bold", color="#1E6B4F", zorder=2)

    card(133.5, 25.0, 49, 25.5, "llm_chat_logs.timings（JSON）",
         "记录单次请求 6 阶段毫秒耗时：\n"
         "prepare / retrieve / rerank / llm / first_token / total\n"
         "+ total_tokens / model_name / status\n"
         "接口：GET /api/logs（分页 + 状态筛选）",
         "#FFFFFF", "#3F8A55", "#1E6B4F")

    card(133.5, 54.5, 49, 26.5, "agent_traces（步级 Span 树）",
         "按 run_id 记录每次 Agent 运行的细粒度事件：\n"
         "· llm Span（模型、Tokens、finish_reason）\n"
         "· tool Span（工具名、入出参、耗时）\n"
         "· guardrail / approval Span（拦截与审批审计）\n"
         "接口：GET /api/agent/runs & /traces",
         "#FFFFFF", "#2E8A9A", "#195A66")

    card(133.5, 85.0, 49, 32.0, "ops_work_orders + 看板聚合",
         "工单台账：GET / PATCH /api/agent/work-orders\n"
         "支持 open → in_progress → resolved 状态流转\n\n"
         "双向消费：\n"
         "· NovaDashboard：KPI / P95 / 阶段占比 / 热力图\n"
         "· runlogs.vue：调用明细 / 轨迹回放 / 工单审批台账",
         "#FFFFFF", "#4A5568", "#1F2937")

    # 栏间连线
    arrow(62, 52, 68, 42, "#D46B08", "SSE", 65.0, 44.5)
    arrow(62, 82, 68, 82, "#C43B3B", "SSE", 65.0, 79.5)
    arrow(68, 108, 62, 98, "#4F46E5", "洞察", 65.0, 105.0, ls="--")

    arrow(124, 42, 130, 38, "#3F8A55", "写日志", 127.0, 37.5)
    arrow(124, 76, 130, 68, "#2E8A9A", "写 Span", 127.0, 69.5)
    arrow(130, 104, 124, 108, "#1E6B4F", "聚合", 127.0, 109.0, ls="--")

    # 底部注释
    ax.text(6, 126.8,
            "说明：所有 /api/* 均通过 Vite Preview（本地）或 Nginx（Docker）同源反代至 FastAPI :8000；SSE 响应头带 X-Accel-Buffering: no 避免网关缓冲。",
            fontsize=8.4, color="#555555")

    out = Path(__file__).resolve().parent / "全链路可观测与Nova双界面架构图.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("saved:", out)
    return out


if __name__ == "__main__":
    render()
