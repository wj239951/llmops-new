# -*- coding: utf-8 -*-
"""图片输入评测：对 cases.jsonl 里的每条样本跑 OCR，与人工标注对比并打分。

用法（在仓库根目录或任意目录均可）：
    .venv/Scripts/python.exe experiments/image_eval/score.py
    .venv/Scripts/python.exe experiments/image_eval/score.py --cases experiments/image_eval/cases.jsonl --out experiments/image_eval/results

设计约定：
- 直接调用生产链路 app.services.image_input.extract_image_text，测的就是线上行为
- 不依赖 GPU / 网络；RapidOCR 纯 CPU
- 输入图片放在 images/ 下，cases.jsonl 里用相对文件名
- 指标：字符准确率（1-编辑距离）、关键实体召回、幻觉率、耗时
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent.parent / "llmops-backend"
sys.path.insert(0, str(BACKEND))

from app.services.image_input import extract_image_text  # noqa: E402

# 与 docs/22 一致：字符准确率 = 1 - 编辑距离 / max(len)，空白归一化
_WS = re.compile(r"\s+")
_ENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-_./]{1,}")


def normalize(s: str) -> str:
    return _WS.sub("", s or "")


def edit_distance(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def char_accuracy(gt: str, pred: str) -> float:
    a, b = normalize(gt), normalize(pred)
    if not a:
        return 1.0 if not b else 0.0
    return max(0.0, 1.0 - edit_distance(a, b) / max(len(a), len(b)))


def entities(s: str) -> set[str]:
    """型号/编号/参数这类检索关键实体：字母数字串（长度≥2）。

    先剥离全部空白再切分：OCR 常把 `Error 500` 识别成 `Error500`、
    把 `knowledge.index ` 的尾部空格吞掉。这类纯空白差异不应算实体丢失，
    否则会把「字符准确率 0.99」的样本误判成「实体召回 0.5」。
    """
    compact = re.sub(r"\s+", "", s or "")
    return {t.lower() for t in _ENTITY.findall(compact) if len(t) >= 2}


def entity_metrics(gt: str, pred: str) -> tuple[float, float]:
    g, p = entities(gt), entities(pred)
    if not g:
        return 1.0, 0.0
    recall = len(g & p) / len(g)
    hallucination = len(p - g) / len(p) if p else 0.0
    return recall, hallucination


def load_cases(path: Path) -> list[dict]:
    rows = []
    for ln, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{path}:{ln} JSON 解析失败：{exc}")
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=Path, default=HERE / "cases.jsonl")
    ap.add_argument("--images", type=Path, default=HERE / "images")
    ap.add_argument("--out", type=Path, default=HERE / "results")
    args = ap.parse_args()

    cases = load_cases(args.cases)
    if not cases:
        raise SystemExit(f"评测集为空：{args.cases}")

    args.out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    outdir = args.out / stamp
    outdir.mkdir(parents=True, exist_ok=True)

    per_case = []
    t_start = time.perf_counter()
    for case in cases:
        img = args.images / case["image"]
        rec = {k: case.get(k) for k in ("id", "category", "quality", "image", "gt", "query", "note")}
        if not img.exists():
            rec.update(applied=False, reason="image_missing", char_acc=None,
                       entity_recall=None, hallucination=None, ms=0, pred="")
            per_case.append(rec)
            print(f"[{case['id']}] 跳过：图片不存在 {img}")
            continue

        b64 = base64.b64encode(img.read_bytes()).decode()
        meta = extract_image_text("data:image/" + img.suffix.lstrip(".") + ";base64," + b64)
        pred = meta.get("text", "")
        gt = case.get("gt", "")
        ca = char_accuracy(gt, pred)
        er, hr = entity_metrics(gt, pred)
        rec.update(applied=meta.get("applied"), reason=meta.get("reason"),
                   engine=meta.get("engine"), char_acc=round(ca, 4),
                   entity_recall=round(er, 4), hallucination=round(hr, 4),
                   ms=meta.get("ms"), chars=meta.get("chars"),
                   truncated=meta.get("truncated"), pred=pred)
        per_case.append(rec)
        flag = "" if meta.get("applied") else f"  <{meta.get('reason')}>"
        print(f"[{case['id']}] acc={ca:.3f} recall={er:.2f} hallu={hr:.2f} {meta.get('ms')}ms{flag}")

    elapsed = time.perf_counter() - t_start
    valid = [r for r in per_case if r.get("applied")]
    total = len(cases)

    def agg(rows: list[dict]) -> dict:
        if not rows:
            return {"n": 0}
        n = len(rows)
        return {
            "n": n,
            "char_acc": round(sum(r["char_acc"] for r in rows) / n, 4),
            "entity_recall": round(sum(r["entity_recall"] for r in rows) / n, 4),
            "hallucination": round(sum(r["hallucination"] for r in rows) / n, 4),
            "mean_ms": round(sum(r["ms"] for r in rows) / n, 1),
        }

    summary = {
        "time": stamp,
        "n_total": total,
        "n_valid": len(valid),
        "overall": agg(valid),
        "by_category": {},
        "by_quality": {},
        "elapsed_s": round(elapsed, 1),
        "note": "字符准确率=1-编辑距离（空白归一化）；实体召回=GT中字母数字串被读出的比例；幻觉率=OCR实体中GT没有的比例",
    }
    for key, field in (("by_category", "category"), ("by_quality", "quality")):
        buckets: dict[str, list[dict]] = {}
        for r in valid:
            buckets.setdefault(r.get(field) or "unknown", []).append(r)
        summary[key] = {k: agg(v) for k, v in sorted(buckets.items())}

    (outdir / "per_case.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in per_case) + "\n", encoding="utf-8")
    (outdir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("\n" + "=" * 56)
    print(f"样本 {len(valid)}/{total} 有效  |  字符准确率 {summary['overall'].get('char_acc', '-')}"
          f"  |  实体召回 {summary['overall'].get('entity_recall', '-')}"
          f"  |  幻觉率 {summary['overall'].get('hallucination', '-')}"
          f"  |  平均 {summary['overall'].get('mean_ms', '-')}ms")
    print(f"结果：{outdir}")
    if len(valid) < 10:
        print("提示：有效样本不足 10 张，结论仅供 smoke test，不要用于选型决策。")


if __name__ == "__main__":
    main()
