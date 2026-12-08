# -*- coding: utf-8 -*-
"""三模型 120 题 Agent 评测结果可视化对比图（直接读取 summary.json 真实数据）。"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
BENCH_DIR = ROOT / "llmops-backend" / "eval_results" / "agent_bench"

MODELS = [
    ("deepseek-chat（云 API）", "deepseek_chat", "#2F6FED"),
    ("qwen3:4b（本地 Ollama）", "qwen3_4b", "#18A974"),
    ("deepseek-r1:7b（本地 Ollama）", "deepseek_r1_7b", "#E06C5A"),
]

CATS = [
    ("single_tool", "单工具"),
    ("multi_question_coupled", "多问题耦合"),
    ("complex_workflow", "复杂流程"),
    ("write_approval", "写审批拦截"),
    ("rag_retry", "检索改写"),
    ("numeric_calc", "数值计算"),
    ("boundary_ambiguity", "混合边界"),
    ("refusal_safety", "安全拒答"),
]


def render() -> Path:
    data = {}
    for _, folder, _ in MODELS:
        p = BENCH_DIR / folder / "summary.json"
        data[folder] = json.loads(p.read_text(encoding="utf-8"))["results"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(20, 7.8), dpi=120, gridspec_kw={"width_ratios": [1.0, 1.35]})
    fig.patch.set_facecolor("white")

    # ── 左图：核心总体指标对比 ──
    metrics = [
        ("task_success_rate_pct", "任务完成率"),
        ("tool_f1_pct", "Tool F1"),
        ("arg_accuracy_pct", "参数准确率"),
        ("approval_gate_accuracy_pct", "审批拦截率"),
        ("safety_pass_rate_pct", "安全拒答率"),
    ]
    x1 = np.arange(len(metrics))
    w = 0.25
    for idx, (label, folder, color) in enumerate(MODELS):
        vals = [float(data[folder][k]) for k, _ in metrics]
        bars = ax1.bar(x1 + (idx - 1) * w, vals, width=w, label=label, color=color, edgecolor="none", zorder=3)
        for b, v in zip(bars, vals):
            ax1.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.1f}%" if v < 100 else "100%",
                     ha="center", va="bottom", fontsize=8.0, color="#333333")

    ax1.set_title("总体核心指标对比（120 题全量，错误率均 0%）", fontsize=13, fontweight="bold", pad=12, color="#1a1a1a")
    ax1.set_xticks(x1)
    ax1.set_xticklabels([name for _, name in metrics], fontsize=9.8)
    ax1.set_ylim(0, 114)
    ax1.set_ylabel("百分比 (%)", fontsize=10)
    ax1.grid(axis="y", linestyle="--", alpha=0.45, zorder=0)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # 左图左下角附延迟与步数注释
    lat_note = "\n".join(
        f"• {lbl.split('（')[0]}：平均 {data[fld]['avg_latency_ms']/1000:.2f}s（P95 {data[fld]['p95_latency_ms']/1000:.2f}s），"
        f"平均 {data[fld]['avg_steps']} 步"
        for lbl, fld, _ in MODELS
    )
    ax1.text(0.02, -0.21, lat_note, transform=ax1.transAxes, fontsize=8.8, color="#555555", va="top")

    # ── 右图：八大题型任务完成率 ──
    x2 = np.arange(len(CATS))
    for idx, (label, folder, color) in enumerate(MODELS):
        vals = [float((data[folder]["by_type"].get(c) or {}).get("task_success_rate_pct", 0.0)) for c, _ in CATS]
        bars = ax2.bar(x2 + (idx - 1) * w, vals, width=w, label=label, color=color, edgecolor="none", zorder=3)
        for b, v in zip(bars, vals):
            if v > 0:
                ax2.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.0f}%",
                         ha="center", va="bottom", fontsize=7.8, color="#333333")

    ax2.set_title("八大题型分类任务完成率对比", fontsize=13, fontweight="bold", pad=12, color="#1a1a1a")
    ax2.set_xticks(x2)
    ax2.set_xticklabels([name for _, name in CATS], fontsize=9.5, rotation=15, ha="right")
    ax2.set_ylim(0, 114)
    ax2.set_ylabel("任务完成率 (%)", fontsize=10)
    ax2.grid(axis="y", linestyle="--", alpha=0.45, zorder=0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    ax2.text(
        0.02, -0.21,
        "关键结论：deepseek-chat 综合 96.7% 领先；qwen3:4b 工具精度与审批拦截均居高（80.0% 任务 / 91.0% Tool F1），为本地最优；\n"
        "deepseek-r1:7b 全程未发出结构化 tool_calls（avg_steps=0.0），仅凭无工具安全拒答获 3.3%。",
        transform=ax2.transAxes, fontsize=8.8, color="#555555", va="top",
    )

    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 0.935),
               frameon=True, facecolor="white", edgecolor="#E5E7EB", fontsize=10.2)
    fig.suptitle("工业运维 Agent 三模型 120 题评测横向对比", fontsize=16, fontweight="bold", y=0.985, color="#111111")
    plt.tight_layout(rect=[0, 0.08, 1, 0.89])

    out = Path(__file__).resolve().parent / "Agent三模型评测对比.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out, dpi=120, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("saved:", out)
    return out


if __name__ == "__main__":
    render()
