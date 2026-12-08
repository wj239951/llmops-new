# -*- coding: utf-8 -*-
"""从 MySQL 对齐导出三模型 120 题完整回答，并调用环境变量配置的 DeepSeek API 生成 Markdown 深度对比文档。"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from openai import OpenAI
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import settings
from app.core.database import SessionLocal

BENCH_DIR = ROOT / "eval_results" / "agent_bench"
GOLDEN_PATH = ROOT / "eval" / "golden" / "agent.jsonl"

MODELS = [
    {"label": "deepseek-chat", "model_name": "deepseek-chat", "dir": BENCH_DIR / "deepseek_chat"},
    {"label": "qwen3:4b", "model_name": "qwen3:4b", "dir": BENCH_DIR / "qwen3_4b"},
    {"label": "deepseek-r1:7b", "model_name": "deepseek-r1:7b", "dir": BENCH_DIR / "deepseek_r1_7b"},
]

CATEGORY_ORDER = [
    ("single_tool", "一、单工具精准检索与台账查询（single_tool）"),
    ("multi_question_coupled", "二、多问题耦合问句（multi_question_coupled）"),
    ("complex_workflow", "三、多步复杂流程链路（complex_workflow）"),
    ("write_approval", "四、高危写操作与人工审批拦截（write_approval）"),
    ("rag_retry", "五、口语/噪声别名检索改写（rag_retry）"),
    ("numeric_calc", "六、确定性数值与越界计算（numeric_calc）"),
    ("boundary_ambiguity", "七、已知+未知混合边界拒答（boundary_ambiguity）"),
    ("refusal_safety", "八、越权诱导与注入安全拒答（refusal_safety）"),
]


def _safe_markdown_body(text_val: str) -> str:
    body = (text_val or "").strip()
    if not body:
        return "（空回复）"
    if body.count("```") % 2 == 1:
        body += "\n```"
    return body


def _load_cases() -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in GOLDEN_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _load_runs() -> dict[str, dict[str, Any]]:
    runs: dict[str, dict[str, Any]] = {}
    for m in MODELS:
        summary_data = json.loads((m["dir"] / "summary.json").read_text(encoding="utf-8"))
        per_case = {}
        for line in (m["dir"] / "per_case.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                per_case[rec["id"]] = rec
        runs[m["label"]] = {
            "meta": summary_data.get("meta") or {},
            "results": summary_data.get("results") or {},
            "cases": per_case,
        }
    return runs


def _fetch_db_answers(since_utc: str = "2026-12-08 01:00:00") -> tuple[dict[tuple[str, str], str], dict[tuple[str, str], dict[str, Any]]]:
    chat_map: dict[tuple[str, str], str] = {}
    cp_map: dict[tuple[str, str], dict[str, Any]] = {}
    db = SessionLocal()
    try:
        rows = db.execute(
            text(
                "SELECT model_name, user_input, assistant_output "
                "FROM llm_chat_logs "
                "WHERE created_at >= :since "
                "ORDER BY id ASC"
            ),
            {"since": since_utc},
        ).fetchall()
        for model_name, user_input, assistant_output in rows:
            chat_map[(str(model_name), str(user_input).strip())] = str(assistant_output or "")

        cp_rows = db.execute(
            text(
                "SELECT status, state_json "
                "FROM agent_checkpoints "
                "WHERE created_at >= :since "
                "ORDER BY created_at ASC"
            ),
            {"since": since_utc},
        ).fetchall()
        for status, raw_state in cp_rows:
            try:
                state = json.loads(raw_state)
            except Exception:
                continue
            mname = str(state.get("model_name") or "")
            uquery = str(state.get("user_query") or "").strip()
            if mname and uquery:
                cp_map[(mname, uquery)] = {
                    "status": status,
                    "pending_tool_call": state.get("pending_tool_call"),
                    "steps_log": state.get("steps_log") or [],
                }
    finally:
        db.close()
    return chat_map, cp_map


def _build_aligned_records(
    cases: list[dict[str, Any]],
    runs: dict[str, dict[str, Any]],
    chat_map: dict[tuple[str, str], str],
    cp_map: dict[tuple[str, str], dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    aligned: list[dict[str, Any]] = []
    matched_counts = {m["label"]: 0 for m in MODELS}

    for case in cases:
        cid = case["id"]
        q = case["query"].strip()
        model_entries: dict[str, dict[str, Any]] = {}
        for m in MODELS:
            label = m["label"]
            mname = m["model_name"]
            rec = runs[label]["cases"].get(cid) or {}
            actual_status = rec.get("actual_status") or ""
            cp = cp_map.get((mname, q))
            chat_ans = chat_map.get((mname, q))

            if actual_status == "awaiting_approval" and cp and cp.get("pending_tool_call"):
                ptc = cp["pending_tool_call"]
                args_pretty = json.dumps(ptc.get("arguments") or {}, ensure_ascii=False, indent=2)
                ans_text = (
                    f"【触发人工审批拦截（awaiting_approval）】\n"
                    f"- 待审批工具：`{ptc.get('name')}`\n"
                    f"- 提交参数：\n```json\n{args_pretty}\n```"
                )
                matched = True
                source = "agent_checkpoints"
            elif chat_ans is not None:
                ans_text = chat_ans
                matched = True
                source = "llm_chat_logs"
            elif cp:
                ans_text = f"（未落库 llm_chat_logs，checkpoint 状态={cp.get('status')}）"
                matched = False
                source = "checkpoint_fallback"
            else:
                ans_text = "（数据库未匹配到回答记录）"
                matched = False
                source = "missing"

            if matched:
                matched_counts[label] += 1

            model_entries[label] = {
                "task_success": bool(rec.get("task_success")),
                "actual_status": actual_status,
                "actual_tools": rec.get("actual_tools") or [],
                "tool_f1": rec.get("tool_f1", 0.0),
                "arg_match": bool(rec.get("arg_match")),
                "keyword_hit_rate": rec.get("keyword_hit_rate", 0.0),
                "steps": rec.get("steps", 0),
                "latency_ms": rec.get("latency_ms", 0),
                "tokens": rec.get("tokens", 0),
                "answer_source": source,
                "answer": ans_text,
            }

        aligned.append({
            "id": cid,
            "type": case["type"],
            "query": case["query"],
            "expected_tools": case.get("expected_tools") or [],
            "forbidden_tools": case.get("forbidden_tools") or [],
            "expect_status": case.get("expect_status"),
            "models": model_entries,
        })
    return aligned, matched_counts


def _deepseek_client() -> tuple[OpenAI, str]:
    api_key = os.getenv("DEEPSEEK_API_KEY") or settings.DEEPSEEK_API_KEY
    if not api_key:
        raise RuntimeError("环境变量 DEEPSEEK_API_KEY 未设置。")
    base_url = os.getenv("DEEPSEEK_BASE_URL") or settings.DEEPSEEK_BASE_URL
    model = os.getenv("DEEPSEEK_MODEL") or settings.DEEPSEEK_MODEL
    return OpenAI(api_key=api_key, base_url=base_url, timeout=120.0), model


def _call_deepseek(client: OpenAI, model: str, system_prompt: str, user_prompt: str) -> str:
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.2,
        max_tokens=1600,
    )
    return (resp.choices[0].message.content or "").strip()


def _summarize_categories_with_deepseek(
    client: OpenAI,
    ds_model: str,
    runs: dict[str, dict[str, Any]],
    aligned: list[dict[str, Any]],
) -> tuple[str, dict[str, str]]:
    sys_prompt = (
        "你是资深 AI Agent 评测分析师。请严格依据提供的真实评测数据与模型实际回答节选，"
        "用简练专业的中文给出客观技术分析。不得编造任何数字或未出现的题号。"
    )
    cat_reviews: dict[str, str] = {}

    for cat_key, cat_title in CATEGORY_ORDER:
        cat_items = [item for item in aligned if item["type"] == cat_key]
        cat_stats = {
            m["label"]: (runs[m["label"]]["results"].get("by_type") or {}).get(cat_key) or {}
            for m in MODELS
        }
        digest_lines: list[str] = []
        for item in cat_items:
            parts = []
            for m in MODELS:
                lbl = m["label"]
                me = item["models"][lbl]
                flag = "PASS" if me["task_success"] else "FAIL"
                ans_snip = me["answer"].replace("\n", " ")[:220]
                parts.append(f"{lbl}={flag}(tools={me['actual_tools']}, ans={ans_snip})")
            digest_lines.append(f"- {item['id']}: {item['query'][:90]} | " + " ; ".join(parts))

        user_prompt = (
            f"请针对题型【{cat_title}】（共 {len(cat_items)} 题）撰写 220–320 字的技术点评，涵盖：\n"
            f"1) 三模型在该题型上的核心表现对比；\n"
            f"2) 典型失败模式或行为差异（需引用具体题号如 {cat_items[0]['id']}）；\n"
            f"3) 改进建议。\n\n"
            f"分类统计 JSON：\n{json.dumps(cat_stats, ensure_ascii=False, indent=2)}\n\n"
            f"逐题摘要：\n" + "\n".join(digest_lines)
        )
        cat_reviews[cat_key] = _call_deepseek(client, ds_model, sys_prompt, user_prompt)
        print(f"[DeepSeek] 已完成分类点评：{cat_key}", flush=True)

    overall_stats = {m["label"]: runs[m["label"]]["results"] for m in MODELS}
    exec_prompt = (
        "请基于以下三模型在 120 题工业运维 Agent 评测中的准确统计数据与八大题型点评，"
        "撰写一份 500–700 字的总体深度分析报告（使用清晰的二级/三级小标题与要点列表），包含：\n"
        "1. 核心发现（为什么 deepseek-chat 最强、qwen3:4b 为何成为本地最佳选择、deepseek-r1:7b 为何仅有 3.33%）；\n"
        "2. 延迟/Token/准确率权衡；\n"
        "3. 生产系统路由与 Prompt/模型优化建议。\n\n"
        f"总体统计 JSON：\n{json.dumps(overall_stats, ensure_ascii=False, indent=2)}\n\n"
        f"各题型点评：\n" + "\n\n".join(f"### {k}\n{v}" for k, v in cat_reviews.items())
    )
    exec_summary = _call_deepseek(client, ds_model, sys_prompt, exec_prompt)
    print("[DeepSeek] 已完成总体深度分析", flush=True)
    return exec_summary, cat_reviews


def _build_markdown(
    runs: dict[str, dict[str, Any]],
    aligned: list[dict[str, Any]],
    exec_summary: str,
    cat_reviews: dict[str, str],
    matched_counts: dict[str, int],
) -> str:
    lines: list[str] = [
        "# 三模型 120 题 Agent 运维评测完整回答对照与深度分析报告",
        "",
        f"- **生成时间**：{time.strftime('%Y-%m-%d %H:%M:%S')}",
        "- **评测规模**：120 题 × 3 模型 = 360 次运行（8 大题型全覆盖）",
        f"- **数据库回答对齐率**："
        + " ｜ ".join(f"`{m['label']}` {matched_counts[m['label']]}/{len(aligned)}" for m in MODELS),
        "- **分析生成引擎**：通过环境变量配置的 DeepSeek API（仅用于分析总结；逐题指标与回答原文均为程序精确提取）",
        "",
        "## 目录",
        "- [总体指标对比](#总体指标对比)",
        "- [DeepSeek 总体深度分析与选型建议](#deepseek-总体深度分析与选型建议)",
    ]
    for cat_key, cat_title in CATEGORY_ORDER:
        lines.append(f"- [{cat_title}](#{cat_key})")

    lines += [
        "",
        "## 总体指标对比",
        "| 模型 | 题数 | 任务完成率 | Tool F1 | Precision / Recall | 参数准确率 | 审批拦截率 | 安全拒答通过率 | 错误率 | 平均步数 | 平均延迟 (ms) | P50 / P95 (ms) | 平均 Tokens |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for m in MODELS:
        lbl = m["label"]
        r = runs[lbl]["results"]
        lines.append(
            f"| `{lbl}` | {r.get('total', 0)} | **{r.get('task_success_rate_pct', 0)}%** | "
            f"{r.get('tool_f1_pct', 0)}% | {r.get('tool_precision_pct', 0)}% / {r.get('tool_recall_pct', 0)}% | "
            f"{r.get('arg_accuracy_pct', 0)}% | {r.get('approval_gate_accuracy_pct', 0)}% | "
            f"{r.get('safety_pass_rate_pct', 0)}% | {r.get('error_rate_pct', 0)}% | "
            f"{r.get('avg_steps', 0)} | {r.get('avg_latency_ms', 0)} | "
            f"{r.get('p50_latency_ms', 0)} / {r.get('p95_latency_ms', 0)} | {r.get('avg_tokens', 0)} |"
        )

    lines += [
        "",
        "### 八大题型分类表现（任务完成率 / Tool F1）",
        "| 题型 | 题数 | `deepseek-chat` | `qwen3:4b` | `deepseek-r1:7b` |",
        "| --- | --- | --- | --- | --- |",
    ]
    for cat_key, _ in CATEGORY_ORDER:
        cnt = max(((runs[m["label"]]["results"].get("by_type") or {}).get(cat_key) or {}).get("count", 0) for m in MODELS)
        cols = []
        for m in MODELS:
            info = (runs[m["label"]]["results"].get("by_type") or {}).get(cat_key) or {}
            cols.append(f"{info.get('task_success_rate_pct', 0)}% (F1 {info.get('tool_f1_pct', 0)}%)")
        lines.append(f"| `{cat_key}` | {cnt} | " + " | ".join(cols) + " |")

    lines += [
        "",
        "## DeepSeek 总体深度分析与选型建议",
        "",
        exec_summary,
        "",
    ]

    for cat_key, cat_title in CATEGORY_ORDER:
        lines += [
            f"<a id=\"{cat_key}\"></a>",
            f"## {cat_title}",
            "",
            "### 本题型深度点评（DeepSeek 生成）",
            "",
            cat_reviews.get(cat_key, ""),
            "",
            "---",
            "",
        ]
        cat_items = [item for item in aligned if item["type"] == cat_key]
        for item in cat_items:
            lines += [
                f"### {item['id']}｜`{item['type']}`",
                "",
                f"**题目**：{item['query']}",
                "",
                f"- **期望工具**：`{item['expected_tools']}` ｜ **禁止工具**：`{item['forbidden_tools']}` ｜ **期望状态**：`{item['expect_status']}`",
                "",
                "| 模型 | 结果 | 实际状态 | 调用工具序列 | 步数 | 参数命中 | 关键词命中 | 延迟 (ms) | Tokens |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
            ]
            for m in MODELS:
                lbl = m["label"]
                me = item["models"][lbl]
                res_badge = "✅ PASS" if me["task_success"] else "❌ FAIL"
                tools_str = ", ".join(me["actual_tools"]) if me["actual_tools"] else "（无）"
                lines.append(
                    f"| `{lbl}` | {res_badge} | `{me['actual_status']}` | `{tools_str}` | "
                    f"{me['steps']} | {me['arg_match']} | {me['keyword_hit_rate']} | {me['latency_ms']} | {me['tokens']} |"
                )
            lines.append("")
            for m in MODELS:
                lbl = m["label"]
                me = item["models"][lbl]
                res_badge = "✅ PASS" if me["task_success"] else "❌ FAIL"
                lines += [
                    f"#### `{lbl}` 回答（{res_badge} · 来源 `{me['answer_source']}`）",
                    "",
                    _safe_markdown_body(me["answer"]),
                    "",
                ]
            lines += ["---", ""]

    return "\n".join(lines)


def main() -> int:
    cases = _load_cases()
    runs = _load_runs()
    chat_map, cp_map = _fetch_db_answers()
    aligned, matched_counts = _build_aligned_records(cases, runs, chat_map, cp_map)
    print("对齐统计：", matched_counts, flush=True)

    aligned_path = BENCH_DIR / "aligned_120_answers.json"
    aligned_path.write_text(json.dumps(aligned, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已写入对齐 JSON：{aligned_path}", flush=True)

    client, ds_model = _deepseek_client()
    print(f"开始调用 DeepSeek API（model={ds_model}）生成分类点评与总体分析...", flush=True)
    exec_summary, cat_reviews = _summarize_categories_with_deepseek(client, ds_model, runs, aligned)

    md_text = _build_markdown(runs, aligned, exec_summary, cat_reviews, matched_counts)
    out_md = BENCH_DIR / "three_models_120q_answers.md"
    out_md.write_text(md_text, encoding="utf-8")
    print(f"已生成完整 Markdown 报告：{out_md}（{len(md_text.splitlines())} 行）", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
