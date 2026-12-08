# -*- coding: utf-8 -*-
"""补充可视化（运维层）：模型服务拓扑 / 能力开关与降级 / 评测体系全图。

沿用 draw_guide.py 的 Canvas 与配色，全部相对路径，换机器可直接重跑。

运行：
    D:/anaconda/python.exe docs/draw_ops.py
输出：docs/模型服务拓扑.png、docs/能力开关与降级.png、docs/评测体系全图.png
"""
from pathlib import Path

from draw_guide import Canvas, COL

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

HERE = Path(__file__).resolve().parent


def draw_services():
    c = Canvas(1240, 1000, "模型与服务拓扑 · 谁在哪个进程、占什么资源",
               "6 类模型能力 / 3 个本地服务进程 + 2 个云 API；6GB 显存是硬约束（docs/23）")

    c.label(45, 100, "① 本地进程（自托管）", size=13, color="#141414")
    local = [
        ("FastAPI 后端  :8000", ["uvicorn app.main:app", "编排 / RAG / SSE 流式"], "api"),
        ("清洗服务  :8010", ["tools/clean_server.py", "Qwen3.5-0.8B-TextPreprocessor", "需手动启动，默认未启用"], "orc"),
        ("Ollama  :11434", ["deepseek-r1:7b（对话）", "bge-m3-cpu（embedding）", "num_gpu 0 强制 CPU"], "fe"),
        ("RapidOCR", ["进程内 onnxruntime", "CPU ~2s / 张，零幻觉", "无独立端口"], "rag"),
    ]
    for i, (t, lines, key) in enumerate(local):
        c.box(45 + i * 292, 118, 275, 118, t, lines, key=key, fs=10.6, lfs=8.6, align="left")

    c.label(45, 265, "② 云端 API（可选替换）", size=13, color="#141414")
    cloud = [
        ("DeepSeek API", ["deepseek-chat（生成）", "OpenAI 兼容 SDK"], "ext"),
        ("SiliconFlow", ["bge-reranker-v2-m3（精排）", "bge-m3（embedding 备选）"], "ext"),
    ]
    for i, (t, lines, key) in enumerate(cloud):
        c.box(45 + i * 292, 283, 275, 92, t, lines, key=key, fs=10.6, lfs=8.6, align="left")

    c.label(45, 400, "③ 存储", size=13, color="#141414")
    store = [
        ("MySQL  :3306", ["conversations / messages", "knowledge / chat_logs / prompts"], "data"),
        ("Chroma（本地）", ["collection: knowledge_bge_m3", "bge-m3 1024 维 / cosine"], "data"),
        ("原始文档 / 评测集", ["knowledge_files（TXT/PDF）", "experiments/*.jsonl"], "data"),
    ]
    for i, (t, lines, key) in enumerate(store):
        c.box(45 + i * 395, 418, 375, 88, t, lines, key=key, fs=10.6, lfs=8.6, align="left")

    c.label(45, 535, "④ 6GB 显存约束与隔离方案（docs/23）", size=13, color="#B4514F")
    c.box(45, 553, 555, 100, "冲突：两个模型不能共存",
          ["清洗模型 fp16 ~1.6GB + Ollama bge-m3 ~3.8GB > 6GB",
           "实测：清洗服务上 GPU 后 embedding 立刻 OOM，RAG 全量 500"],
          key="warn", fs=10.8, lfs=8.8, align="left")
    c.box(620, 553, 575, 100, "解法：embedding 挪 CPU",
          ["ollama create bge-m3-cpu（PARAMETER num_gpu 0）",
           ".env → OLLAMA_EMBEDDING_MODEL=bge-m3-cpu；GPU 全给清洗模型"],
          key="ok", fs=10.8, lfs=8.8, align="left")
    c.box(45, 668, 1150, 72, "踩坑记录：转 GGUF 交给 Ollama 不可行",
          ["qwen3_5 架构（混合线性注意力 + 视觉塔）在 Ollama 0.40.16 只提供 MLX 后端，Windows 没有 MLX → 转换成功但推理失败"],
          key="mod", fs=10.6, lfs=8.8, align="left")

    c.label(45, 770, "⑤ 端口与启动", size=13, color="#141414")
    ports = [
        ("3000", "前端 nginx / Vite", "fe"),
        ("8000", "FastAPI 后端", "api"),
        ("8010", "清洗服务（手动启动）", "orc"),
        ("11434", "Ollama", "data"),
        ("3306", "MySQL（仅容器）", "ext"),
    ]
    for i, (p, d, key) in enumerate(ports):
        c.box(45 + i * 236, 788, 220, 78, ":" + p, [d], key=key, fs=11, lfs=8.2, align="left")

    c.note(45, 905, "统一范式：可选依赖 + 启动懒加载 + 失败自动降级 + 配置级/请求级双开关，主链路零依赖可跑",
           size=9.4, color="#6a6a6a")
    c.save("模型服务拓扑.png")


def draw_switches():
    c = Canvas(1240, 940, "能力开关与降级矩阵 · 挂了会怎样",
               "所有可选能力都能单独关掉；任一失败都不影响聊天主链路（配置取自 config.py 默认值与 .env 实际值）")

    heads = ["能力", "配置项", "默认值", "实际运行", "失败 / 关闭时行为"]
    xs = [45, 235, 525, 700, 860]
    ws = [180, 280, 165, 150, 335]
    for x, w, h in zip(xs, ws, heads):
        c.box(x, 95, w, 36, h, [], key="mod", fs=10)

    rows = [
        ("输入清洗", "INPUT_CLEAN_MODE", "off", "off", "不清洗；失败按 FALLBACK=rule", "orc"),
        ("精细清洗通道", "INPUT_CLEAN_MODEL_ALLOWED", "true", "true", "8010 不通 → 回退规则清洗", "orc"),
        ("图片输入 / OCR", "IMAGE_INPUT_ENABLED", "true", "true", "引擎异常 → 忽略图片", "rag"),
        ("混合检索", "RAG_HYBRID_ENABLED", "true", "true", "退回纯向量检索", "rag"),
        ("精排", "RAG_RERANK_ENABLED", "true", "cloud", "云端重试 1 次 → 不精排", "rag"),
        ("查询改写", "RAG_QUERY_REWRITE_MODE", "rule", "rule", "规则改写；llm 模式才调模型", "api"),
        ("查询分解", "QUERY_DECOMPOSE_ENABLED", "off", "off", "不拆问句", "api"),
        ("会话记忆", "memory_enabled（请求级）", "按请求", "按请求", "不加载历史，本轮独立", "fe"),
        ("生成提供商", "model_provider", "ollama", "ollama", "可切 deepseek 云 API", "ext"),
        ("embedding", "EMBEDDING_PROVIDER", "ollama", "bge-m3-cpu", "可切 siliconflow 云端", "data"),
    ]
    for i, (name, cfg, dflt, actual, fallback, key) in enumerate(rows):
        y = 137 + i * 62
        for j, (x, w, val) in enumerate(zip(xs, ws, (name, cfg, dflt, actual, fallback))):
            k = key if j == 0 else "mod"
            fs = 8.4 if j == 1 else (8.8 if j == 4 else 9.8)
            c.box(x, y, w, 56, val, [], key=k, fs=fs)
    c.line(30, 82, 1180, 680, "mod", lw=0.8, ls="--")

    c.label(45, 795, "三条降级原则", size=13, color="#141414")
    rules = [
        ("不影响主链路", ["图片/清洗/精排任一失败", "都只做能力降级，不返回 5xx"], "ok"),
        ("原文始终保留", ["req.query 原样写库与展示", "清洗结果只用于检索 / 提问"], "data"),
        ("开关互不越权", ["use_clean=false 一律不清洗", "use_clean_model 只升级通道"], "fe"),
    ]
    for i, (t, d, key) in enumerate(rules):
        c.box(45 + i * 395, 815, 375, 92, t, d, key=key, fs=11, lfs=8.8, align="left")
    c.save("能力开关与降级.png")


def draw_eval_system():
    c = Canvas(1240, 960, "评测体系全图 · 数据怎么来、怎么判",
               "6 套评测集 + 4 类评测脚本；指标退化即门禁失败（docs/20 评测收口）")

    c.label(45, 100, "① 检索层评测集（experiments/*.jsonl）", size=13, color="#141414")
    banks = [
        ("eval_bank.jsonl", "183 条", "阈值标定主集", "rag"),
        ("eval_qa.jsonl", "45 条", "自然语言", "rag"),
        ("eval_qa_hard.jsonl", "15 条", "难题", "rag"),
        ("eval_qa_token.jsonl", "15 条", "搜索框短查询", "rag"),
        ("eval_multiturn.jsonl", "20 条", "多轮改写", "rag"),
    ]
    for i, (n, cnt, sub, key) in enumerate(banks):
        c.box(45 + i * 236, 118, 220, 86, n, [cnt, sub], key=key, fs=9.8, lfs=8.6, align="left")

    c.label(45, 230, "② 端到端与专项评测", size=13, color="#141414")
    suites = [
        ("eval_e2e.jsonl", ["30 题：可答 10 / 拒答 20", "整体通过率 93.3%，引用溯源 100%"], "api"),
        ("结构蒸馏评测", ["OmniDocBench 30 页中文子集", "TEDS / Text Edit / Reading Order", "清洗能力回归 rule+teacher"], "rag"),
        ("图片输入评测（docs/24）", ["3 合成 + 27 退化增强 = 30 张", "字符准确率 0.999 / 实体召回 0.983", "待补 15–20 张真实手机照片"], "orc"),
    ]
    for i, (t, lines, key) in enumerate(suites):
        c.box(45 + i * 395, 248, 375, 112, t, lines, key=key, fs=10.5, lfs=8.6, align="left")

    c.label(45, 390, "③ 指标口径（各套不混用）", size=13, color="#141414")
    metrics = [
        ("检索层", ["Recall@6 / 命中率", "无答案误放行 / P95"], "rag"),
        ("端到端", ["answerable 正确率", "拒答率 / 引用正确率 / grounding"], "api"),
        ("结构蒸馏", ["Table TEDS ↑", "Text Edit ↓ / Reading Order ↓"], "rag"),
        ("图片输入", ["char_acc（1−编辑距离）", "entity_recall / hallucination"], "orc"),
    ]
    for i, (t, d, key) in enumerate(metrics):
        c.box(45 + i * 292, 408, 275, 92, t, d, key=key, fs=10.6, lfs=8.6, align="left")

    c.label(45, 530, "④ 复现命令", size=13, color="#141414")
    cmds = [
        ("检索三模式", "cd llmops-backend && python -m eval run --modes dense,hybrid,rerank", "rag"),
        ("指标门禁", "--gate eval_results/baseline/summary.json（退化 → 退出码非 0）", "ok"),
        ("图片评测", "python experiments/image_eval/score.py（纯 CPU，约 2s/张）", "orc"),
        ("退化增强", "python experiments/image_eval/augment.py（合成图 → 9 类退化）", "orc"),
    ]
    for i, (t, cmd, key) in enumerate(cmds):
        c.box(45, 548 + i * 62, 1150, 54, t, [cmd], key=key, fs=10.2, lfs=8.8, align="left")

    c.label(45, 820, "⑤ 已知边界", size=13, color="#B4514F")
    c.box(45, 838, 1150, 82, "评测集规模与分布限制",
          ["检索：75 条合成题、阈值处于刀刃值；端到端：仅 30 题；图片：仅 3 张合成图 + 27 张同源退化图",
           "结论：图片评测在补齐真实手机照片前不构成选型依据，三类样本（real_/aug_/clean）须分开统计"],
          key="warn", fs=10.6, lfs=8.8, align="left")
    c.save("评测体系全图.png")


if __name__ == "__main__":
    draw_services()
    draw_switches()
    draw_eval_system()
