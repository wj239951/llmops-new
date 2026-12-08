# -*- coding: utf-8 -*-
"""从干净的合成图生成退化图，模拟用户随手拍的真实条件。

用途：没有真实生产图片时，先用退化增强覆盖 docs/22 §5 列出的拍摄问题
（反光、倾斜、模糊、低光等），让评测不至于只测到理想合成图。

注意：退化图 ≠ 真实照片。它用于「发现 OCR 在哪类退化上掉得厉害」，
不能替代真实照片做最终选型。补真实图后应与本评估集分开统计（quality=real_*）。

用法：
    llmops-backend/.venv/Scripts/python.exe experiments/image_eval/augment.py
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
IMAGES = HERE / "images"
random.seed(20261119)


def perspective(img: np.ndarray, max_deg: float = 8.0) -> np.ndarray:
    """轻微透视 + 旋转，模拟手机没端平。"""
    h, w = img.shape[:2]
    cx, cy = w / 2, h / 2
    angle = random.uniform(-max_deg, max_deg)
    M = cv2.getRotationMatrix2D((cx, cy), angle, 1.0)
    # 叠加轻微透视（四角随机位移）
    dx = random.uniform(-0.03, 0.03) * w
    dy = random.uniform(-0.02, 0.02) * h
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[dx, dy], [w - dx, dy], [w - dx + dx / 2, h - dy], [dx / 2, h - dy]])
    P = cv2.getPerspectiveTransform(src, dst)
    out = cv2.warpPerspective(img, P, (w, h), borderValue=(250, 250, 248))
    return cv2.warpAffine(out, M, (w, h), borderValue=(250, 250, 248))


def motion_blur(img: np.ndarray, k: int = 11) -> np.ndarray:
    """手抖造成的方向性运动模糊。"""
    angle = random.uniform(0, 180)
    c = math.cos(angle) * (k - 1) / 2
    s = math.sin(angle) * (k - 1) / 2
    center = (k - 1) / 2
    M = np.array([[math.cos(angle), math.sin(angle), -c + center],
                  [-math.sin(angle), math.cos(angle), s + center]], dtype=np.float32)
    kern = cv2.getGaussianKernel(k, 0.7 * k)
    kern = np.outer(kern, np.array([1.0]))
    rot = cv2.warpAffine(kern, M, (k, k))
    return cv2.filter2D(img, -1, rot / rot.sum())


def glare(img: np.ndarray) -> np.ndarray:
    """局部反光叠加：一块高亮区域 + 轻微对比度下降。"""
    h, w = img.shape[:2]
    out = img.copy().astype(np.float32)
    for _ in range(random.randint(1, 2)):
        gx, gy = random.randint(0, w), random.randint(0, h)
        r = random.randint(int(min(h, w) * 0.12), int(min(h, w) * 0.32))
        mask = np.zeros((h, w), np.float32)
        cv2.circle(mask, (gx, gy), r, 1.0, -1)
        mask = cv2.GaussianBlur(mask, (0, 0), r * 0.4)
        out += mask[..., None] * random.uniform(60, 130)
    return np.clip(out, 0, 255).astype(np.uint8)


def lowlight(img: np.ndarray) -> np.ndarray:
    """低光 + 传感器噪点。"""
    out = img.astype(np.float32) * random.uniform(0.35, 0.55)
    noise = np.random.normal(0, random.uniform(6, 14), img.shape).astype(np.float32)
    return np.clip(out + noise, 0, 255).astype(np.uint8)


def jpeg_artifact(img: np.ndarray) -> np.ndarray:
    """聊天软件反复压缩的块状伪影。"""
    q = random.randint(12, 35)
    ok, enc = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])
    return cv2.imdecode(enc, cv2.IMREAD_COLOR) if ok else img


def read_img(path: Path) -> np.ndarray:
    arr = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if arr is None:
        raise SystemExit(f"无法读取图片：{path}")
    return arr


def save_img(path: Path, arr: np.ndarray) -> None:
    cv2.imencode(path.suffix, arr)[1].tofile(str(path))


RECIPES = {
    "tilt": [perspective],
    "blur": [motion_blur],
    "glare": [glare],
    "lowlight": [lowlight],
    "chat": [jpeg_artifact],
    "tilt_blur": [perspective, motion_blur],
    "glare_tilt": [glare, perspective],
    "lowlight_blur": [lowlight, motion_blur],
    "harsh": [perspective, motion_blur, glare, jpeg_artifact],
}


def main() -> None:
    cases = [json.loads(x) for x in (HERE / "cases.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    sources = [c for c in cases if c["id"].startswith("syn")]
    if not sources:
        raise SystemExit("cases.jsonl 里没有 syn* 合成图作为源")

    new_cases = []
    for src in sources:
        base = read_img(IMAGES / src["image"])
        for quality, fns in RECIPES.items():
            arr = base.copy()
            for fn in fns:
                arr = fn(arr)
            name = f"aug_{src['id']}_{quality}.jpg"
            save_img(IMAGES / name, arr)
            new_cases.append({
                "id": f"{src['id']}_{quality}",
                "category": src["category"],
                "quality": f"aug_{quality}",
                "image": name,
                "gt": src["gt"],
                "query": src.get("query", ""),
                "note": f"退化增强：{quality}（源 {src['image']}），非真实照片",
            })
            print("生成", name)

    out = HERE / "cases.jsonl"
    existing = out.read_text(encoding="utf-8").rstrip("\n")
    out.write_text(existing + "\n" + "\n".join(json.dumps(c, ensure_ascii=False) for c in new_cases) + "\n", encoding="utf-8")
    print(f"\n共生成 {len(new_cases)} 条增强样本，已追加到 cases.jsonl")


if __name__ == "__main__":
    main()
