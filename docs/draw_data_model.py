# -*- coding: utf-8 -*-
"""数据模型（MySQL 9 张表）与 Chroma / BM25 双存储同步架构图。"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def render() -> Path:
    W, H = 192, 140
    fig, ax = plt.subplots(figsize=(22, 16), dpi=110)
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")

    ax.text(W / 2, 6.0, "数据模型（MySQL 8 · 9 张表）与双存储同步机制", ha="center", fontsize=18.5,
            fontweight="bold", color="#141414")
    ax.text(W / 2, 11.8, "业务元数据与台账落 MySQL 8，正文向量落 Chroma（bge-m3 1024 维），关键词索引懒加载至内存 BM25；更新/删除严格先 MySQL 后向量库",
            ha="center", fontsize=10.0, color="#666666")

    def table_card(x, y, w, h, name, subtitle, fields, header_bg, border_c):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.1",
                                    facecolor="#FFFFFF", edgecolor=border_c, linewidth=1.4, zorder=2))
        ax.add_patch(FancyBboxPatch((x, y), w, 6.2, boxstyle="round,pad=0,rounding_size=1.1",
                                    facecolor=header_bg, edgecolor=border_c, linewidth=1.2, zorder=3))
        ax.text(x + 2.0, y + 3.2, name, ha="left", va="center", fontsize=9.4,
                fontweight="bold", color="#FFFFFF", zorder=4)
        ax.text(x + w - 1.8, y + 3.2, subtitle, ha="right", va="center", fontsize=7.6,
                color="#F0F4F8", zorder=4)
        ax.text(x + 2.2, y + 8.6, "\n".join(fields), ha="left", va="top", fontsize=7.9,
                color="#2C353D", linespacing=1.45, family="Microsoft YaHei", zorder=4)

    def arrow(x0, y0, x1, y1, color="#4A5568", label="", lx=None, ly=None, ls="-"):
        ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=12,
                                     linewidth=1.4, color=color, linestyle=ls, shrinkA=0, shrinkB=0, zorder=5))
        if label:
            tx = (x0 + x1) / 2 if lx is None else lx
            ty = (y0 + y1) / 2 if ly is None else ly
            ax.text(tx, ty, label, ha="center", va="center", fontsize=7.8, color=color, fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.16", facecolor="white", edgecolor="none", alpha=0.92), zorder=6)

    # ── 区域 1：对话与 Prompt 域（左列）──────────────────────────────
    ax.add_patch(FancyBboxPatch((6, 17), 56, 76, boxstyle="round,pad=0,rounding_size=1.5",
                                facecolor="#F4F8FD", edgecolor="#9BB8DB", linewidth=1.3, linestyle="--", zorder=1))
    ax.text(9.0, 20.6, "域 A：对话记忆与 Prompt 管理（3 表）", fontsize=10.0, fontweight="bold", color="#2B578C", zorder=2)

    table_card(9.5, 24.5, 49, 17.5, "conversations", "会话表",
               ["PK  id (varchar 64 · UUID)",
                "    title / created_at / updated_at",
                "    用于左侧会话列表与上下文分组"],
               "#4A78B5", "#4A78B5")

    table_card(9.5, 46.5, 49, 25.0, "llm_chat_logs", "全量调用日志",
               ["PK  id (int auto_inc)",
                "FK  conversation_id -> conversations.id",
                "    user_input / assistant_output / prompt_name",
                "    model_provider / model_name / total_tokens",
                "    latency_ms / timings (JSON: 6 阶段耗时)",
                "    status (success/failed) / error_message"],
               "#3A66A0", "#3A66A0")

    table_card(9.5, 75.0, 49, 14.8, "prompts", "Prompt 模板",
               ["PK  id (int) · name / system_prompt",
                "    description / created_at / updated_at"],
               "#5C85BD", "#5C85BD")

    arrow(34, 42.0, 34, 46.5, "#3A66A0", "1 : N", 39.2, 44.3)

    # ── 区域 2：知识库与双存储检索域（中列）──────────────────────────
    ax.add_patch(FancyBboxPatch((67, 17), 57, 104, boxstyle="round,pad=0,rounding_size=1.5",
                                facecolor="#F2FAF5", edgecolor="#8DC5A0", linewidth=1.3, linestyle="--", zorder=1))
    ax.text(70.0, 20.6, "域 B：知识库与三级检索双存储（1 表 + 2 索引）", fontsize=10.0, fontweight="bold", color="#236638", zorder=2)

    table_card(70.5, 24.5, 50, 22.0, "knowledge_docs", "MySQL 真相源",
               ["PK  id (int) · title / category / source",
                "    content (longtext · 原文持久存储)",
                "    created_at / updated_at",
                "    更新/删除先提交 MySQL，再同步删建向量"],
               "#3F8A55", "#3F8A55")

    # 同步切块框
    ax.add_patch(FancyBboxPatch((72.5, 51.5), 46, 13.5, boxstyle="round,pad=0,rounding_size=1.0",
                                facecolor="#FFFDF5", edgecolor="#D49B38", linewidth=1.3, zorder=2))
    ax.text(95.5, 55.2, "中文标点切块 + 向量化通道", ha="center", va="center", fontsize=9.1,
            fontweight="bold", color="#9C6500", zorder=3)
    ax.text(95.5, 60.4, "只对正文向量化（标题入 metadata 防相似度漂移）\nOllama bge-m3 / SiliconFlow bge-m3（1024 维互通）",
            ha="center", va="center", fontsize=7.9, color="#4A4A4A", linespacing=1.4, zorder=3)

    table_card(70.5, 70.0, 50, 22.0, "Chroma VectorStore", "cosine 空间 · 持久化卷",
               ["    embedding: 1024 维 bge-m3 浮点向量",
                "    document: 切块正文（chunk_size / overlap）",
                "    metadata: {doc_id, title, chunk_index}",
                "    孤儿向量检测：反查不到 doc_id 记 warning"],
               "#2E8A9A", "#2E8A9A")

    table_card(70.5, 96.5, 50, 20.5, "jieba / BM25 内存索引", "可选混合检索",
               ["    首次检索从 Chroma 懒加载构建倒排",
                "    与 Dense 召回并行，经 RRF (k=60) 融合",
                "    文档增删改后自动失效重建；异常降级纯向量"],
               "#5B7C8D", "#5B7C8D")

    arrow(95.5, 46.5, 95.5, 51.5, "#3F8A55", "增/改触发", 104.0, 49.0)
    arrow(95.5, 65.0, 95.5, 70.0, "#2E8A9A", "add_texts", 104.5, 67.5)
    arrow(95.5, 92.0, 95.5, 96.5, "#5B7C8D", "懒加载", 102.5, 94.2, ls="--")

    # ── 区域 3：工业运维 Agent 业务与审计域（右列）────────────────────
    ax.add_patch(FancyBboxPatch((129, 17), 57, 104, boxstyle="round,pad=0,rounding_size=1.5",
                                facecolor="#FBF5FF", edgecolor="#BBA0DC", linewidth=1.3, linestyle="--", zorder=1))
    ax.text(132.0, 20.6, "域 C：工业运维台账与 Agent 审计（5 表）", fontsize=10.0, fontweight="bold", color="#5B348F", zorder=2)

    table_card(132.5, 24.5, 50, 17.5, "ops_equipment", "设备台账",
               ["PK  equipment_code (如 ZX-1200 / GA-90)",
                "    status / running_hours / maintenance_interval",
                "    active_fault_code / workshop / specs"],
               "#7A54B0", "#7A54B0")

    table_card(132.5, 44.5, 50, 15.5, "ops_spare_parts", "备件库存",
               ["PK  part_code · name / stock_qty / safety_stock",
                "    location / unit（用于识别紧缺备件）"],
               "#8E62C4", "#8E62C4")

    table_card(132.5, 62.5, 50, 18.0, "ops_work_orders", "检修工单（受控写入）",
               ["PK  order_no · FK equipment_code",
                "    title / fault_code / priority / status",
                "    requested_by / approved_by（HITL 落库）"],
               "#C43B3B", "#C43B3B")

    table_card(132.5, 83.0, 50, 16.5, "agent_checkpoints", "HITL 断点状态",
               ["PK  run_id · conversation_id / status",
                "    state_json（保存待审批消息栈与参数）"],
               "#D46B08", "#D46B08")

    table_card(132.5, 102.0, 50, 16.0, "agent_traces", "步级执行轨迹 Span",
               ["FK  run_id · step_index / span_type",
                "    llm / tool / guardrail / approval 耗时与入出参"],
               "#4A5568", "#4A5568")

    # 跨表关联线：右侧留白槽绕行，不穿过 ops_spare_parts
    ax.plot([182.5, 184.5, 184.5], [33.5, 33.5, 71.5], color="#C43B3B", linewidth=1.3, linestyle="--", zorder=5)
    arrow(184.5, 71.5, 182.5, 71.5, "#C43B3B", ls="--")
    arrow(157.5, 99.5, 157.5, 102.0, "#4A5568")

    # 底部一致性与运维说明
    ax.add_patch(FancyBboxPatch((6, 124.5), 180, 11.5, boxstyle="round,pad=0,rounding_size=1.0",
                                facecolor="#F8F9FA", edgecolor="#D8DDE3", linewidth=1.1, zorder=1))
    ax.text(9.0, 128.2, "关键一致性与恢复保障：", fontsize=9.2, fontweight="bold", color="#222222", zorder=2)
    ax.text(9.0, 132.5,
            "1) 删除不存在文档先查存在返回 404；  2) Chroma 丢失可随时执行 python tools/reindex_knowledge.py 从 MySQL 全量重建；  "
            "3) llm_chat_logs 与 agent_checkpoints 按 conversation_id 关联，高危工单经审批后写入 ops_work_orders。",
            fontsize=8.1, color="#4A4A4A", zorder=2)

    out = Path(__file__).resolve().parent / "数据模型与双存储同步图.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("saved:", out)
    return out


if __name__ == "__main__":
    render()
