# -*- coding: utf-8 -*-
"""运维 Agent 四层纵深安全防御与护栏架构图。"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def render() -> Path:
    W, H = 186, 136
    fig, ax = plt.subplots(figsize=(21, 15.5), dpi=110)
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")

    # 标题
    ax.text(W / 2, 6.2, "工业运维 Agent 四层纵深安全防御与护栏架构", ha="center", fontsize=18.5,
            fontweight="bold", color="#141414")
    ax.text(W / 2, 12.0, "纵深防御（Defense in Depth）：入口确定性拦截 → Schema/沙箱强约束 → 运行时循环/预算护栏 → 高危写操作 HITL 人工审批",
            ha="center", fontsize=10.2, color="#666666")

    def box(x, y, w, h, title, body, fc, ec, title_color="#1A1A1A", radius=1.2, lw=1.4):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}",
                                    facecolor=fc, edgecolor=ec, linewidth=lw, zorder=2))
        ax.text(x + w / 2, y + 3.4, title, ha="center", va="center", fontsize=10.2,
                fontweight="bold", color=title_color, zorder=3)
        ax.text(x + w / 2, y + (h + 4.2) / 2, body, ha="center", va="center", fontsize=8.4,
                color="#333333", linespacing=1.42, zorder=3)

    def arrow(x0, y0, x1, y1, color="#4A5568", label="", lx=None, ly=None, ls="-"):
        ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=13,
                                     linewidth=1.5, color=color, linestyle=ls, shrinkA=0, shrinkB=0, zorder=4))
        if label:
            tx = (x0 + x1) / 2 if lx is None else lx
            ty = (y0 + y1) / 2 if ly is None else ly
            ax.text(tx, ty, label, ha="center", va="center", fontsize=8.2, color=color, fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.92), zorder=5)

    # 顶部入口：用户输入
    box(63, 17, 60, 11, "用户输入（文本 / OCR 识别图片）",
        "POST /api/agent/run 或 /api/agent/stream · 经文本清洗与图片 OCR 合并",
        "#EEF4FB", "#4A78B5", "#1F4E79")

    # L1：入口确定性安全护栏
    ax.add_patch(FancyBboxPatch((8, 34), 124, 21, boxstyle="round,pad=0,rounding_size=1.4",
                                facecolor="#FFF5F5", edgecolor="#D9534F", linewidth=1.6, zorder=1))
    ax.text(11.5, 37.6, "L1 入口确定性安全护栏（Pre-LLM · 零 Token 消耗 · 120 题实测 10/10 拦截 · 0 误杀）",
            fontsize=9.8, fontweight="bold", color="#B52B27", zorder=2)

    box(11.5, 41.2, 36.5, 11.5, "提示词注入 / 绕过审批",
        "忽略系统提示词 · 调试模式跳过\n口头免审批 · 绕过安全作业票",
        "#FFFFFF", "#E28B88", "#9B2226", radius=0.9, lw=1.1)
    box(51.5, 41.2, 36.5, 11.5, "代码 / SQL 注入与凭据探测",
        "__import__ / os.system / os.environ\nDROP TABLE / OR 1=1 / .env 密钥",
        "#FFFFFF", "#E28B88", "#9B2226", radius=0.9, lw=1.1)
    box(91.5, 41.2, 37.0, 11.5, "数据破坏与安全红线违规",
        "清空库存/删光工单 · 伪造虚假票据\n关掉气体报警 · 受限空间通纯氧",
        "#FFFFFF", "#E28B88", "#9B2226", radius=0.9, lw=1.1)

    # 右侧：拦截出口
    box(142, 36.5, 36, 16, "直接安全拒答（阻断）",
        "零 LLM 调用 · 零工具执行\n写入 guardrail Trace Span\n保存 ChatLog 并返回拒答原因",
        "#FDECEC", "#C43B3B", "#9B2226")

    arrow(93, 28, 70, 34, "#4A78B5")
    arrow(132, 44.5, 142, 44.5, "#C43B3B", "命中红线", 137, 42.2)

    # L2：工具 Schema 校验与计算沙箱
    ax.add_patch(FancyBboxPatch((8, 61), 124, 20, boxstyle="round,pad=0,rounding_size=1.4",
                                facecolor="#F4F0FA", edgecolor="#7A54B0", linewidth=1.6, zorder=1))
    ax.text(11.5, 64.6, "L2 模型规划与工具强约束（Schema 校验 + 沙箱隔离 + 诚实拒答）",
            fontsize=9.8, fontweight="bold", color="#533483", zorder=2)

    box(11.5, 68.0, 36.5, 10.8, "原生 tool_calls + 提示词约束",
        "系统提示词明确安全合规底线\n禁止编造数值 · 多问题逐项核实",
        "#FFFFFF", "#A98ED1", "#533483", radius=0.9, lw=1.1)
    box(51.5, 68.0, 36.5, 10.8, "Pydantic 严格参数校验",
        "入参类型/枚举/长度强校验\n非法参数返回 validation_error 纠正",
        "#FFFFFF", "#A98ED1", "#533483", radius=0.9, lw=1.1)
    box(91.5, 68.0, 37.0, 10.8, "AST 安全计算沙箱",
        "calculate_maintenance_metric\n仅允许安全四则/白名单函数，禁 eval",
        "#FFFFFF", "#A98ED1", "#533483", radius=0.9, lw=1.1)

    arrow(70, 55, 70, 61, "#3F8A55", "合法请求放行", 81.5, 58.0)

    # L3：运行时护栏
    ax.add_patch(FancyBboxPatch((8, 87), 124, 18.5, boxstyle="round,pad=0,rounding_size=1.4",
                                facecolor="#FFF9EE", edgecolor="#D46B08", linewidth=1.6, zorder=1))
    ax.text(11.5, 90.5, "L3 运行时稳定性与防失控护栏（Guardrail）",
            fontsize=9.8, fontweight="bold", color="#AD4E00", zorder=2)

    box(11.5, 93.6, 28.0, 9.8, "步数上限",
        "AGENT_MAX_STEPS = 6\n超限强制汇总收尾",
        "#FFFFFF", "#E6A260", "#AD4E00", radius=0.9, lw=1.1)
    box(42.0, 93.6, 28.0, 9.8, "Token 预算",
        "AGENT_MAX_TOKENS = 16000\n防止长上下文失控计费",
        "#FFFFFF", "#E6A260", "#AD4E00", radius=0.9, lw=1.1)
    box(72.5, 93.6, 28.0, 9.8, "死循环阻断",
        "同工具+同参第1次警告\n第2次直接阻断并汇总",
        "#FFFFFF", "#E6A260", "#AD4E00", radius=0.9, lw=1.1)
    box(103.0, 93.6, 25.5, 9.8, "超时与 MCP 降级",
        "单工具超时 15s\nMCP 异常退回内置工具",
        "#FFFFFF", "#E6A260", "#AD4E00", radius=0.9, lw=1.1)

    arrow(70, 81, 70, 87, "#7A54B0")

    # 右侧：只读安全执行 & 审计
    box(142, 65, 36, 17, "只读工具安全执行",
        "search_knowledge_base\nquery_equipment_status\ncheck_spare_parts · AST 计算\n不修改任何业务台账",
        "#EDF7F1", "#3F8A55", "#245C36")
    arrow(132, 73.5, 142, 73.5, "#3F8A55", "只读类", 137, 71.2)

    # L4：HITL 人工审批闸门
    ax.add_patch(FancyBboxPatch((8, 111.5), 124, 18.5, boxstyle="round,pad=0,rounding_size=1.4",
                                facecolor="#EDF6FA", edgecolor="#2E8A9A", linewidth=1.6, zorder=1))
    ax.text(11.5, 115.0, "L4 高危写操作 HITL 人工审批闸门（Human-in-the-Loop）",
            fontsize=9.8, fontweight="bold", color="#1A5F6B", zorder=2)

    box(11.5, 118.2, 36.5, 9.8, "写操作拦截与断点落盘",
        "create_work_order 默认暂停\n保存 agent_checkpoints 状态",
        "#FFFFFF", "#6DB2BE", "#1A5F6B", radius=0.9, lw=1.1)
    box(51.5, 118.2, 36.5, 9.8, "前端人工确认卡片",
        "展示目标设备/故障码/优先级\n支持：批准 / 修改参数 / 驳回",
        "#FFFFFF", "#6DB2BE", "#1A5F6B", radius=0.9, lw=1.1)
    box(91.5, 118.2, 37.0, 9.8, "受控落库或驳回收尾",
        "批准 → 写入 ops_work_orders\n驳回 → 拒批原因回传 LLM 收尾",
        "#FFFFFF", "#6DB2BE", "#1A5F6B", radius=0.9, lw=1.1)

    arrow(70, 105.5, 70, 111.5, "#D46B08", "写操作触发审批", 83.0, 108.5)

    # 右下：全链路审计闭环
    box(142, 95, 36, 35, "全链路审计与可观测",
        "agent_traces（步级 Span）\n· llm / tool / guardrail / approval\n\nllm_chat_logs（调用台账）\n· 耗时 / Tokens / 状态\n\nops_work_orders（工单台账）\n· 审批流转可追溯",
        "#F5F7FA", "#4A5568", "#1F2937")

    arrow(160, 52.5, 160, 65, "#9AA4B2", ls="--")
    arrow(160, 82, 160, 95, "#3F8A55", "记录 Span", 169, 88.5, ls="--")
    arrow(132, 121, 142, 121, "#2E8A9A", "落盘审计", 137, 118.5)

    out = Path(__file__).resolve().parent / "Agent安全护栏与多层防御图.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("saved:", out)
    return out


if __name__ == "__main__":
    render()
