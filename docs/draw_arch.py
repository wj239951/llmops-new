# -*- coding: utf-8 -*-
"""项目架构图 v5：经典 RAG + 工业运维 Agent 双轨架构（带 HITL 审批、MCP 与 120 题评测）。"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

W = 140
COL = {
    "fe": ("#E8F1FB", "#4A78B5"),
    "api": ("#EAF5EC", "#3F8A55"),
    "orc": ("#FFF4E5", "#C4832B"),
    "agent": ("#FFF0E0", "#D46B08"),
    "rag": ("#F3ECFA", "#7A54B0"),
    "data": ("#EAF6F8", "#2E8A9A"),
    "ext": ("#FBE9E9", "#B4514F"),
}
TITLE_H, LINE_H, PAD_TOP, PAD_BOT = 3.8, 2.5, 2.4, 2.0


def box_h(n: int) -> float:
    return PAD_TOP + TITLE_H + n * LINE_H + PAD_BOT


def render() -> Path:
    fig, ax = plt.subplots(figsize=(20, 29), dpi=110)
    ax.axis("off")

    state = {"y": 11.5, "max_bottom": 11.5}
    coords: dict[str, tuple[float, float, float, float]] = {}

    def band(label: str, sub: str = "") -> float:
        y = state["y"]
        state["band_start"] = y
        ax.text(3.0, y + 3.0, label, fontsize=13.5, fontweight="bold", color="#222222", va="center")
        if sub:
            ax.text(W - 3.0, y + 3.0, sub, fontsize=9.2, color="#7a7a7a", va="center", ha="right")
        state["max_bottom"] = y + 7.2
        return y + 7.2

    def close_band(extra_pad: float = 3.6) -> float:
        bottom = state["max_bottom"]
        ax.add_patch(
            FancyBboxPatch(
                (1.5, state["band_start"]),
                W - 3.0,
                bottom + extra_pad - state["band_start"],
                boxstyle="round,pad=0,rounding_size=1.0",
                linewidth=0.8,
                edgecolor="#E6E8EC",
                facecolor="#F7F8FA",
                zorder=0,
            )
        )
        state["y"] = bottom + extra_pad + 4.8
        return bottom + extra_pad

    def box(name: str, x: float, y: float, w: float, title: str, lines: list[str], key: str, fs: float = 11.0, lfs: float = 8.9) -> float:
        fill, edge = COL[key]
        h = box_h(len(lines))
        ax.add_patch(
            FancyBboxPatch(
                (x, y), w, h,
                boxstyle="round,pad=0,rounding_size=0.8",
                linewidth=1.4, edgecolor=edge, facecolor=fill, zorder=2,
            )
        )
        ax.text(x + w / 2, y + PAD_TOP + TITLE_H * 0.42, title, ha="center", va="center",
                fontsize=fs, fontweight="bold", color="#1a1a1a", zorder=3)
        for i, line in enumerate(lines):
            ax.text(x + w / 2, y + PAD_TOP + TITLE_H + i * LINE_H + 0.5, line,
                    ha="center", va="center", fontsize=lfs, color="#404040", zorder=3)
        coords[name] = (x, y, w, h)
        state["max_bottom"] = max(state["max_bottom"], y + h)
        return y + h

    def arrow(x0: float, y0: float, x1: float, y1: float, text: str = "", color: str = "#555555",
              ls: str = "-", lw: float = 1.4, dx: float = 1.0, dy: float = 0.0) -> None:
        ax.add_patch(
            FancyArrowPatch(
                (x0, y0), (x1, y1),
                arrowstyle="-|>", mutation_scale=14,
                linewidth=lw, color=color, linestyle=ls,
                shrinkA=1, shrinkB=1, zorder=4,
            )
        )
        if text:
            ax.text((x0 + x1) / 2 + dx, (y0 + y1) / 2 + dy, text,
                    fontsize=8.4, color="#555555", ha="left", va="center", zorder=5,
                    bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.85))

    # ───────── 标题 ─────────
    ax.text(W / 2, 4.0, "工业 LLMOps 与运维 Agent 平台 · 整体架构", ha="center", va="center",
            fontsize=23, fontweight="bold", color="#141414")
    ax.text(W / 2, 8.2, "Vue3 前端 ｜ FastAPI 双轨接入 ｜ ChatService RAG + AgentRuntime ReAct ｜ HITL 审批 + MCP ｜ MySQL 9 表 + Chroma",
            ha="center", va="center", fontsize=10.6, color="#666666")

    # ───────── ① 用户与前端 ─────────
    y = band("① 用户与前端", "Vue3 + TypeScript + Element Plus + Vite ｜ SSE 增量渲染")
    box("fe_chat", 4, y, 40, "Chat Studio（双模式对话）",
        ["经典 RAG / 运维 Agent 模式切换", "图片 OCR + 精排开关 + 溯源展示", "工具轨迹折叠 + HITL 审批确认卡片"], "fe")
    box("fe_prompt", 46, y, 24, "Prompt 编排",
        ["系统提示词模板", "Provider / Model / 温度", "动态模型列表探测"], "fe")
    box("fe_kb", 72, y, 26, "知识库管理",
        ["文档 CRUD 与批量入库", "PDF/MD/TXT/PY 解析切块", "Chroma 同步与删改校验"], "fe")
    box("fe_logs", 100, y, 36, "运行日志与可观测（3 标签页）",
        ["1) 调用日志：耗时 / Token / 状态", "2) Agent Trace：按 Run 查 Span 链路", "3) 工单台账：审批后状态流转闭环"], "fe")
    close_band()

    # ───────── ② API 接入层 ─────────
    y = band("② 接入层（FastAPI :8000）", "Bearer 口令鉴权 ｜ CORS ｜ SSE 关闭代理缓冲")
    box("api_chat", 4, y, 32, "对话与探测接口",
        ["POST /api/chat 及 /stream", "GET /api/chat/options"], "api", fs=10.6)
    box("api_agent", 38, y, 32, "Agent 运行接口",
        ["POST /api/agent/run 及 /stream", "GET /api/agent/tools（含 MCP）"], "api", fs=10.6)
    box("api_hitl", 72, y, 32, "HITL 审批与 Trace 接口",
        ["POST /agent/runs/{id}/approve(/stream)", "GET /agent/runs 与 /traces"], "api", fs=10.6)
    box("api_res", 106, y, 30, "资源与工单接口",
        ["prompts / knowledge / conversations / logs", "GET 与 PATCH /agent/work-orders"], "api", fs=10.4, lfs=8.4)
    close_band()

    # ───────── ③ 双轨编排层 ─────────
    y = band("③ 双轨编排层（ChatService ｜ AgentRuntime）", "经典固定流水线 RAG 与多步自主 ReAct Agent 并行")
    # 左分组框：ChatService
    grp_h = 2 * box_h(3) + 12.0
    ax.add_patch(FancyBboxPatch((3.5, y), 64.0, grp_h, boxstyle="round,pad=0,rounding_size=0.9",
                                linewidth=1.2, edgecolor="#D99B4E", facecolor="#FFFBF4", zorder=1))
    ax.text(5.5, y + 2.5, "ChatService · 经典单轮 RAG 编排", fontsize=11.0, fontweight="bold", color="#9C6018", zorder=2)

    r1_y = y + 5.2
    b1 = box("cs_prep", 5.5, r1_y, 29, "1 输入清洗与 OCR",
             ["rule 规则 / 0.8B 清洗模型", "RapidOCR 图片文字提取", "会话记忆 + 术语归一/改写"], "orc", fs=10.2, lfs=8.5)
    box("cs_ret", 36.5, r1_y, 29, "2 混合检索与门控",
        ["dense + BM25 + RRF(k=60)", "可选 bge-reranker 精排", "hit / weak_hit / no_hit"], "orc", fs=10.2, lfs=8.5)
    r2_y = b1 + 3.2
    box("cs_gen", 5.5, r2_y, 29, "3 Grounded 生成",
        ["文档级去重 Top-3 注入", "无命中短路话术", "DeepSeek / Ollama 流式"], "orc", fs=10.2, lfs=8.5)
    box("cs_chk", 36.5, r2_y, 29, "4 数字校验与落库",
        ["数字级别 grounding 核验", "写 chat_logs / messages", "返回 timings 与 sources"], "orc", fs=10.2, lfs=8.5)

    # 右分组框：AgentRuntime
    ax.add_patch(FancyBboxPatch((70.5, y), 66.0, grp_h, boxstyle="round,pad=0,rounding_size=0.9",
                                linewidth=1.2, edgecolor="#D46B08", facecolor="#FFF7EE", zorder=1))
    ax.text(72.5, y + 2.5, "AgentRuntime · ReAct 多步编排与 HITL 审批", fontsize=11.0, fontweight="bold", color="#AD4E00", zorder=2)

    box("ag_loop", 72.5, r1_y, 30, "1 原生 tool_calls 循环",
        ["最多 max_steps=6 步决策", "流式增量工具参数拼装", "Token 预算与步数护栏"], "agent", fs=10.2, lfs=8.5)
    box("ag_guard", 104.5, r1_y, 30, "2 校验与防循环护栏",
        ["Pydantic Args 严格校验", "重复同参拦截 warning/stop", "Agentic RAG 改写重试"], "agent", fs=10.2, lfs=8.5)
    box("ag_hitl", 72.5, r2_y, 30, "3 写操作 Checkpoint 审批",
        ["高危写操作挂起等待确认", "序列化保存至 MySQL", "支持批准 / 改参 / 驳回恢复"], "agent", fs=10.2, lfs=8.5)
    box("ag_trace", 104.5, r2_y, 30, "4 全链路 Trace 观测",
        ["记录 llm/tool/guardrail/approval", "统计步级耗时与 Tokens", "终态写入 chat_logs & traces"], "agent", fs=10.2, lfs=8.5)
    state["max_bottom"] = max(state["max_bottom"], y + grp_h)
    close_band()

    # ───────── ④ 检索与工具层 ─────────
    y = band("④ 检索与工具层（RAGService + ToolRegistry + MCP）", "检索既服务于对话直出，也作为 Agent 可改写重试工具")
    box("tool_rag", 4, y, 42, "RAGService（混合检索 + 精排）",
        ["Chroma 余弦（bge-m3 1024维）+ jieba BM25", "RRF 融合 + 云端/本地 bge-reranker 精排", "阈值过滤 + exact 型号/报警码保底召回"], "rag", fs=10.6)
    box("tool_builtin", 48, y, 50, "ToolRegistry · 5 大内置运维工具",
        ["只读：search_knowledge_base / query_equipment_status / check_spare_parts", "计算：calculate_maintenance_metric（安全 AST 表达式/工时/越界）", "高危写（需 HITL）：create_work_order（创建运维检修工单）"], "rag", fs=10.6, lfs=8.6)
    box("tool_mcp", 100, y, 36, "MCP 扩展通道（可选挂载）",
        ["MCPStdioClient <-> ops_mcp_server.py", "暴露设备预警与低库存巡检工具", "未启用或异常时自动安全降级"], "rag", fs=10.6)
    close_band()

    # ───────── ⑤ 数据存储与评测资产 ─────────
    y = band("⑤ 数据存储与评测基准", "MySQL 9 张业务/观测表 + Chroma 向量库 + 三档自动化评测")
    box("db_mysql", 4, y, 38, "MySQL 8（9 张表）",
        ["基础 4 表：prompts / knowledge_docs / conversations / logs", "运维 3 表：ops_equipment / ops_spare_parts / ops_work_orders", "观测 2 表：agent_checkpoints / agent_traces"], "data", fs=10.6, lfs=8.5)
    box("db_chroma", 44, y, 28, "Chroma 向量库",
        ["cosine 空间（knowledge_bge_m3）", "doc_id 与 MySQL 增删同步", "本地持久化 chroma_db/"], "data", fs=10.6, lfs=8.6)
    box("db_files", 74, y, 26, "多格式文档入库",
        ["TXT / MD / PDF / PY / JSON", "中文标点切块 + 标题元数据", "支持孤儿向量审计"], "data", fs=10.6, lfs=8.6)
    box("db_eval", 102, y, 34, "评测基准（eval/）",
        ["检索 183 题 + E2E 拒答 30 题", "Agent 120 题（8 大题型全覆盖）", "断点续跑 + 三模型对比报告"], "data", fs=10.6, lfs=8.6)
    close_band()

    # ───────── ⑥ 外部服务与模型资产 ─────────
    y = band("⑥ 外部服务与模型资产", "云端 API 与本地 GPU 推理灵活切换")
    box("ext_ds", 4, y, 32, "DeepSeek 云端 API",
        ["deepseek-chat（原生 tool_calls）", "120 题 Agent 评测 96.67%"], "ext", fs=10.5)
    box("ext_ol", 38, y, 34, "Ollama 本地推理（默认 qwen3:4b）",
        ["qwen3:4b（8K ctx，80.0% / 审批 100%）", "deepseek-r1:7b / bge-m3（对照基线）"], "ext", fs=10.5)
    box("ext_sf", 74, y, 32, "SiliconFlow 云端",
        ["BAAI/bge-m3（1024 维向量）", "BAAI/bge-reranker-v2-m3（云精排）"], "ext", fs=10.5)
    box("ext_cln", 108, y, 28, "clean_server :8010（可选）",
        ["Qwen3.5-0.8B 结构蒸馏清洗", "异常时自动回退 rule 通道"], "ext", fs=10.2)
    close_band()

    # ───────── 跨层连线（走清晰垂直/水平通道）─────────
    def mid_top(k: str) -> tuple[float, float]:
        x, yy, w, h = coords[k]
        return x + w / 2, yy

    def mid_bot(k: str) -> tuple[float, float]:
        x, yy, w, h = coords[k]
        return x + w / 2, yy + h

    # ① -> ②
    arrow(*mid_bot("fe_chat"), *mid_top("api_chat"), "HTTP/SSE", dx=0.8)
    arrow(coords["fe_chat"][0] + coords["fe_chat"][2] * 0.78, mid_bot("fe_chat")[1],
          *mid_top("api_agent"), "Agent", dx=0.8)
    arrow(*mid_bot("fe_logs"), *mid_top("api_hitl"), "Traces/审批", dx=-12.0)
    arrow(*mid_bot("fe_kb"), *mid_top("api_res"), "", dx=0)

    # ② -> ③
    arrow(*mid_bot("api_chat"), mid_top("cs_prep")[0] + 8, mid_top("cs_prep")[1] - 5.2)
    arrow(*mid_bot("api_agent"), *mid_top("ag_loop"), "")
    arrow(*mid_bot("api_hitl"), mid_top("ag_guard")[0] - 8, mid_top("ag_guard")[1] - 5.2, "恢复/查询", dx=0.8)

    # ③内部箭头
    arrow(coords["cs_prep"][0] + coords["cs_prep"][2], coords["cs_prep"][1] + 6,
          coords["cs_ret"][0], coords["cs_ret"][1] + 6)
    arrow(coords["cs_ret"][0] + 14, coords["cs_ret"][1] + coords["cs_ret"][3],
          coords["cs_gen"][0] + 14, coords["cs_gen"][1])
    arrow(coords["cs_gen"][0] + coords["cs_gen"][2], coords["cs_gen"][1] + 6,
          coords["cs_chk"][0], coords["cs_chk"][1] + 6)

    arrow(coords["ag_loop"][0] + coords["ag_loop"][2], coords["ag_loop"][1] + 6,
          coords["ag_guard"][0], coords["ag_guard"][1] + 6)
    arrow(coords["ag_guard"][0] + 15, coords["ag_guard"][1] + coords["ag_guard"][3],
          coords["ag_trace"][0] + 15, coords["ag_trace"][1])
    arrow(coords["ag_loop"][0] + 15, coords["ag_loop"][1] + coords["ag_loop"][3],
          coords["ag_hitl"][0] + 15, coords["ag_hitl"][1])

    # ③ -> ④
    arrow(mid_bot("cs_ret")[0], mid_bot("cs_ret")[1] + 17.5, *mid_top("tool_rag"), "检索", color="#7A54B0", ls="--", dx=1.0)
    arrow(*mid_bot("ag_guard"), *mid_top("tool_builtin"), "工具调度", color="#D46B08", ls="-", dx=1.2, dy=-3.5)
    arrow(coords["ag_trace"][0] + 24, mid_bot("ag_trace")[1], *mid_top("tool_mcp"), "可选MCP", color="#7A54B0", ls="--", dx=0.8)

    # ④ -> ⑤
    arrow(*mid_bot("tool_rag"), *mid_top("db_chroma"), "向量读写", color="#2E8A9A", ls="--", dx=-9.5, dy=-1.5)
    arrow(*mid_bot("tool_builtin"), *mid_top("db_mysql"), "台账/工单读写", color="#2E8A9A", ls="--", dx=2.5, dy=1.2)

    # ⑤ -> ⑥
    arrow(mid_bot("db_mysql")[0] - 6, mid_bot("db_mysql")[1], *mid_top("ext_ds"), "LLM", color="#B4514F", ls=":", dx=0.8)
    arrow(mid_bot("db_chroma")[0], mid_bot("db_chroma")[1], *mid_top("ext_ol"), "本地模型", color="#B4514F", ls=":", dx=0.8)
    arrow(mid_bot("db_files")[0], mid_bot("db_files")[1], *mid_top("ext_sf"), "embed/rerank", color="#B4514F", ls=":", dx=0.8)
    arrow(mid_bot("db_eval")[0], mid_bot("db_eval")[1], *mid_top("ext_cln"), "清洗", color="#B4514F", ls=":", dx=0.8)

    legend_y = state["y"] - 0.8
    ax.text(
        3.0, legend_y,
        "图例：实线 = 请求与工具主链路　　虚线 = 检索 / 数据库读写　　点线 = 外部推理与向量服务调用　｜　"
        "Agent 默认配置：max_steps=6、写操作默认触发 HITL 人工审批、本地默认 qwen3:4b（8K ctx）",
        fontsize=9.0, color="#555555",
    )

    ax.set_xlim(0, W)
    ax.set_ylim(legend_y + 3.5, 0)

    out = Path(__file__).resolve().parent / "项目架构图.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("saved:", out)
    return out


if __name__ == "__main__":
    render()
