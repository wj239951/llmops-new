# -*- coding: utf-8 -*-
"""补充可视化（认知层）：文档地图 / 技术决策演进 / 视觉路线决策。

与既有 draw_*.py 保持一致：Microsoft YaHei、浅色圆角框、同一套配色。
差异：全部使用相对路径（相对本文件），不硬编码 D:\\ 目录，换机器可直接重跑。

运行：
    D:/anaconda/python.exe docs/draw_guide.py
输出：docs/项目文档地图.png、docs/技术决策演进.png、docs/视觉路线决策.png
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

HERE = Path(__file__).resolve().parent
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

COL = {
    "fe": ("#E8F1FB", "#4A78B5"), "api": ("#EAF5EC", "#3F8A55"),
    "orc": ("#FFF4E5", "#C4832B"), "rag": ("#F3ECFA", "#7A54B0"),
    "data": ("#EAF6F8", "#2E8A9A"), "ext": ("#FBE9E9", "#B4514F"),
    "mod": ("#F0F0F0", "#6B6B6B"), "ok": ("#EAF5EC", "#3F8A55"),
    "warn": ("#FBE9E9", "#B4514F"),
}


class Canvas:
    def __init__(self, w, h, title, sub=""):
        self.fig, self.ax = plt.subplots(figsize=(w / 100, h / 100), dpi=110)
        self.ax.set_xlim(0, w)
        self.ax.set_ylim(h, 0)
        self.ax.axis("off")
        self.ax.text(w / 2, 30, title, ha="center", va="center",
                     fontsize=19, fontweight="bold", color="#141414")
        if sub:
            self.ax.text(w / 2, 55, sub, ha="center", va="center",
                         fontsize=10, color="#7a7a7a")

    def box(self, x, y, w, h, title, lines=(), key="mod", fs=11, lfs=8.8,
            align="center", title_color="#1f1f1f"):
        fill, edge = COL[key]
        self.ax.add_patch(FancyBboxPatch((x, y), w, h,
                                         boxstyle="round,pad=0,rounding_size=6",
                                         linewidth=1.3, edgecolor=edge,
                                         facecolor=fill, zorder=2))
        tx = x + w / 2 if align == "center" else x + 12
        ha = "center" if align == "center" else "left"
        self.ax.text(tx, y + 19, title, ha=ha, va="center", fontsize=fs,
                     fontweight="bold", color=title_color, zorder=3)
        for i, ln in enumerate(lines):
            self.ax.text(tx, y + 42 + i * 17, ln, ha=ha, va="center",
                         fontsize=lfs, color="#454545", zorder=3)

    def label(self, x, y, text, size=10, color="#2b2b2b", weight="bold", ha="left"):
        self.ax.text(x, y, text, ha=ha, va="center", fontsize=size,
                     fontweight=weight, color=color)

    def note(self, x, y, text, size=9, color="#6a6a6a", ha="left"):
        self.ax.text(x, y, text, ha=ha, va="center", fontsize=size, color=color)

    def line(self, x, y, w, h, key="mod", lw=1.0, ls="-"):
        self.ax.add_patch(FancyBboxPatch((x, y), w, h,
                                         boxstyle="round,pad=0,rounding_size=5",
                                         linewidth=lw, linestyle=ls,
                                         edgecolor=COL[key][1], facecolor="none", zorder=1))

    def arrow(self, x0, y0, x1, y1, text="", color="#575757", lw=1.4,
              ls="-", fs=8.4, dx=0, dy=-8):
        self.ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1),
                                         arrowstyle="-|>", mutation_scale=13,
                                         linewidth=lw, linestyle=ls, color=color,
                                         shrinkA=0, shrinkB=0, zorder=1))
        if text:
            self.ax.text((x0 + x1) / 2 + dx, (y0 + y1) / 2 + dy, text,
                         ha="center", va="center", fontsize=fs, color="#6a6a6a")

    def save(self, name):
        path = HERE / name
        self.fig.savefig(path, dpi=110, facecolor="white",
                         bbox_inches="tight", pad_inches=0.18)
        plt.close(self.fig)
        print("生成", path.name)


def draw_doc_map():
    c = Canvas(1240, 870, "项目文档地图 · 21 篇编号报告怎么读",
               "编号即时间顺序；按主题分五组，组内从左到右为建议阅读顺序")
    groups = [
        ("① 检索与评测基座", "fe", 85, [
            ("04 评测报告", "基线 / 指标定义"), ("05 Rerank 实验", "精排解决误放行"),
            ("06 混合检索", "BM25 + RRF"), ("13 语料与阈值", "196 篇 / 183 题"),
            ("20 评测收口", "golden 与门禁")]),
        ("② 生成与流式", "api", 255, [
            ("07 流式改造", "SSE 增量输出"), ("16 精排上云", "SiliconFlow / 重标定"),
            ("19 数字 grounding", "逐数字校验")]),
        ("③ 输入治理与拒答", "orc", 360, [
            ("08 清洗接入", "双通道"), ("09 清洗评测", "规则 vs 模型"),
            ("10 查询分解", "师生对比"), ("11 闸门统一", "分解进默认链路"),
            ("14 阈值与改写", "多轮检索"), ("15 冒烟与去重", "文档级去重"),
            ("17 拒答策略", "只依据资料"), ("18 拒答评测", "30 题 96.7%")]),
        ("④ 多模态与图片", "rag", 535, [
            ("21 结构蒸馏", "图 → Markdown（已冻结）"),
            ("22 图片输入", "RapidOCR 落地"),
            ("23 GPU 隔离", "6GB 显存约束"),
            ("24 真实图片评测", "随手发图评测集")]),
        ("⑤ 开发与部署", "data", 640, [
            ("02 代码编写顺序", "开发脉络"), ("03 核心开发流程", "主干流程"),
            ("README / DEPLOY", "架构 / 部署自检"),
            ("experiments/", "评测集与训练脚本")]),
    ]
    w, gap, row2 = 268, 20, 70
    for title, key, y, items in groups:
        c.label(45, y, title, size=12.5, color=COL[key][1])
        for i, (name, sub) in enumerate(items):
            col, row = i % 4, i // 4
            x = 45 + col * (w + gap)
            yy = y + 16 + row * row2
            c.box(x, yy, w, 56, name, [sub], key=key, fs=10.5, lfs=8.5, align="left")
    c.line(30, 70, 1180, 670, "mod", lw=0.8, ls="--")

    c.label(45, 775, "新人推荐路径", size=12.5, color="#141414")
    c.note(45, 810, "README「架构」→ 项目架构图 → 用户输入数据流转图 → 22 图片输入 → 23 GPU 隔离 → 24 真实图片评测集",
           size=9.6, color="#454545")
    c.save("项目文档地图.png")


def draw_evolution():
    c = Canvas(1240, 1200, "技术决策演进 · 每个选择都有实验数据",
               "从「召回不准」到「输入治理」再到「图片」，7 个关键决策点（docs 04–24，纵向为演进顺序）")
    steps = [
        ("04–06", "纯向量 / 混合检索", "Recall@6 都是 100%",
         "误放行 100% → 闸门才是瓶颈，不是召回", "rag"),
        ("05 / 16", "+ 精排 0.92 阈值", "误放行 100% → 0%",
         "命中率 97.3%；代价 P95 45ms → 8.7s，做成请求级开关", "rag"),
        ("17–19", "+ 拒答 / grounding", "30 题 96.7%",
         "只依据资料作答，输出数字逐项与原文校验", "api"),
        ("20", "评测收口", "183 题进 golden",
         "指标退化 → 评测脚本退出码非 0", "data"),
        ("08 / 09 / 23", "输入清洗双通道", "规则 100% / 模型 91.5%",
         "生产默认 off；模型通道失败自动回退 rule", "orc"),
        ("21 → 22", "图片：蒸馏 → OCR", "TEDS 0.231 但文字变差",
         "随手发图选 RapidOCR（CPU ~2s，零幻觉）", "ext"),
        ("24", "真实图片评测集", "3 合成 → 30 退化增强",
         "补真实照片前，不动生产链路", "fe"),
    ]
    for i, (tag, title, metric, decision, key) in enumerate(steps):
        y = 100 + i * 82
        fill, edge = COL[key]
        c.box(45, y, 120, 68, tag, [], key=key, fs=11)
        c.box(175, y, 1000, 68, "", [], key=key)
        c.ax.text(192, y + 21, title, ha="left", va="center", fontsize=11.5,
                  fontweight="bold", color="#1f1f1f")
        c.ax.text(192, y + 47, decision, ha="left", va="center", fontsize=9.2, color="#555555")
        c.ax.text(1155, y + 34, metric, ha="right", va="center", fontsize=9.6,
                  fontweight="bold", color=edge)
        if i < len(steps) - 1:
            c.arrow(105, y + 68, 105, y + 82, color="#a8a8a8", lw=1.1)
    c.line(30, 88, 1180, 585, "mod", lw=0.8, ls="--")

    c.label(45, 705, "三条贯穿始终的工程原则", size=13, color="#141414")
    principles = [
        ("可选能力", ["开关 + 懒加载 + 失败自动降级", "主链路零依赖也能跑"], "fe"),
        ("数据先于选型", ["阈值、配比、方案都来自可复现评测", "指标退化即门禁失败"], "ok"),
        ("原文不改写", ["清洗与 OCR 只影响检索 / 提问", "写库与展示始终用用户原文"], "data"),
    ]
    for i, (t, d, key) in enumerate(principles):
        c.box(45 + i * 395, 725, 375, 78, t, d, key=key, fs=11, lfs=8.8, align="left")

    c.label(45, 845, "视觉路线：唯一一次「做了又放弃」的探索", size=13, color="#B4514F")
    c.box(45, 865, 1130, 92, "21 结构蒸馏：TEDS 0.107 → 0.231（+116%），但 Text Edit 0.284 → 0.361",
          ["结论：整页文档解析有价值，用户随手发图不适用 → 22 选 RapidOCR → 冻结视觉训练线，保留实验报告作为负对照"],
          key="warn", fs=11, lfs=9.2, align="left")

    c.label(45, 995, "当前状态", size=13, color="#141414")
    states = [
        ("生产在用", "RapidOCR / 规则清洗 / 云端精排 / 严格 grounded 生成", "ok"),
        ("默认关闭", "INPUT_CLEAN_MODE=off、8010 服务需手动启动", "mod"),
        ("已冻结", "结构 adapter v4、VLM 端到端方案", "warn"),
        ("待补齐", "15–20 张真实手机照片（评测主线阻塞项）", "orc"),
    ]
    for i, (t, d, key) in enumerate(states):
        c.box(45 + (i % 2) * 590, 1015 + (i // 2) * 82, 565, 68, t, [d],
              key=key, fs=10.8, lfs=8.8, align="left")
    c.save("技术决策演进.png")


def draw_vision_decision():
    c = Canvas(1240, 900, "视觉路线决策 · 为什么是 OCR 而不是 VLM",
               "数据来源：docs/21 结构蒸馏实验、docs/22 图片输入接入（3 张合成图对比）")

    c.label(45, 100, "① 先分清场景，两种场景结论相反", size=13, color="#141414")
    c.box(45, 118, 545, 88, "整页文档解析（扫描件 / 巡检表 → 知识库）",
          ["需要标题层级与表格结构 · TEDS 是衡量指标 · 结构 adapter 有价值"],
          key="rag", fs=11, lfs=9, align="left")
    c.box(620, 118, 575, 88, "用户随手发图（手机照片 / 聊天截图）★ 本项目场景",
          ["只需要把字读准 · 不解析版面 · 零幻觉优先 · 选 RapidOCR"],
          key="ok", fs=11, lfs=9, align="left")

    c.label(45, 240, "② 三方案实测对比（字符准确率 = 1 − 编辑距离，空白归一化）", size=13, color="#141414")
    heads = ["图片", "基线 TextPreprocessor", "+ 结构 adapter_v2", "RapidOCR ★"]
    xs = [45, 260, 555, 850]
    ws = [205, 285, 285, 345]
    for x, w, h in zip(xs, ws, heads):
        c.box(x, 258, w, 34, h, [], key="mod" if h != "RapidOCR ★" else "ok", fs=10)
    rows = [
        ("设备铭牌", "0.912", "0.912", "0.947"),
        ("报错截图", "1.000", "1.000", "1.000"),
        ("巡检表单", "0.962", "1.000", "0.962"),
        ("平均", "0.958", "0.971", "0.970"),
        ("速度", "3–37s (GPU)", "10–37s (GPU)", "~2s (CPU)"),
    ]
    for i, row in enumerate(rows):
        y = 298 + i * 38
        for j, (x, w, val) in enumerate(zip(xs, ws, row)):
            key = "mod" if j != 3 else ("ok" if i < 4 else "fe")
            c.box(x, y, w, 32, val, [], key=key, fs=9.6)
    c.box(45, 500, 1150, 78, "输出质量才是决定因素",
          ["adapter 把铭牌硬套成 <table>，1200kN → 2000kN、ZX-1200 → ZX-12200；基线会拆字加空格；OCR 输出干净行文本、零幻觉"],
          key="warn", fs=11, lfs=9.2, align="left")

    c.label(45, 610, "③ 结构蒸馏的代价：结构↑ / 文字保真↓", size=13, color="#141414")
    c.box(45, 628, 555, 105, "Table TEDS ↑（越高越好）",
          ["基线 0.107 → v1 0.174 → v2 0.231 → v3 0.048",
           "v3 数据最多(3791)却最差：表格页占比 76% → 8%"],
          key="ok", fs=10.8, lfs=9, align="left")
    c.box(620, 628, 575, 105, "Text Edit ↓（越低越好）",
          ["基线 0.284 → v1 0.340 → v2 0.361 → v3 0.420",
           "清洗契约「只改格式不改内容」与视觉猜测本质冲突"],
          key="warn", fs=10.8, lfs=9, align="left")

    c.label(45, 765, "④ 结论", size=13, color="#141414")
    c.box(45, 783, 355, 80, "冻结视觉训练线", ["v4 配方 / VLM 端到端不再投入"],
          key="mod", fs=11, lfs=9, align="left")
    c.box(415, 783, 355, 80, "保留实验报告", ["21/22 作为负对照，记录失败依据"],
          key="data", fs=11, lfs=9, align="left")
    c.box(785, 783, 410, 80, "主线转向真实图片评测", ["docs/24：15–20 张手机自拍补 gt"],
          key="ok", fs=11, lfs=9, align="left")
    c.save("视觉路线决策.png")


if __name__ == "__main__":
    draw_doc_map()
    draw_evolution()
    draw_vision_decision()
