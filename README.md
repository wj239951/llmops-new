# LLMOps 平台 · 工业知识库 RAG 与运维 Agent

> 可本地部署的工业知识库 RAG 与运维 Agent 平台，包含 Prompt 管理、知识库检索、多步运维 Agent（人工审批 + MCP 工具扩展）、会话记忆与调用日志观测。
> 后端 FastAPI，前端 Vue3 + TypeScript，向量检索 Chroma（bge-m3），元数据与业务台账 MySQL 8（9 张表）。

`后端 pytest 161 passed` · `前端 vue-tsc / vite build 通过` · `GitHub Actions CI` · `经典 / Nova 双界面` · `对话与 Agent SSE 流式输出` · `HITL 写操作审批` · `MCP 工具扩展` · `120 题八类 Agent 三模型评测` · `Docker Compose / Windows 原生部署`

---

## 项目说明

项目围绕工业知识库问答和运维 Agent 展开，重点把检索链路、工具调用和评测做成可测量、可复现的工程闭环：

- **入库**：手动录入或上传文件（txt、md、pdf、py、json）→ 解析并按中文标点切块 → bge-m3 向量化 → 写入 Chroma；
- **检索**：余弦相似度宽候选召回 →（可选）jieba/BM25 关键词召回与 RRF 融合 →（可选）bge-reranker 交叉编码器精排 → 阈值过滤与截断 → 拼装上下文；
- **弱命中降级**：top1 仅勉强过线时标记为 `weak_hit`，前端给出提示，避免低置信度结果直接当作正常命中；
- **双存储同步**：MySQL 与 Chroma 同步写/删，反查不到的孤儿向量记入告警日志。

检索阈值、余量和候选池大小均基于仓库内置评测集标定（基础 75 题：45 条自然语言 + 15 条精确编号 + 15 条搜索框短查询，见 [docs/04.评测报告](docs/04.评测报告.md)、[docs/05.Rerank实验报告](docs/05.Rerank实验报告.md)、[docs/06.混合检索实验报告](docs/06.混合检索实验报告.md)），基线数据、阈值扫描过程和已知局限均写在报告里。

## 量化结果（一条命令复现）

| 检索模式 | Recall@6 | 命中率 | 无答案误放行 | P95 延迟 |
| --- | --- | --- | --- | --- |
| 纯向量 cosine | 100% | 100% | **100%** | 45 ms |
| + BM25 混合检索（RRF） | 100% | 100% | **100%** | 75 ms |
| + bge-reranker 精排 | 100% | 97.3% | **0%** | 8.7 s |

- 45 题（37 可答 + 8 无答案）；答案相关性用 LLM-as-judge 抽样 10 题，均分 **4.6 / 5**，4 分以上占 90%。
- 结论：三种模式的 Recall@6 均为 100%，瓶颈在无答案拒答——纯余弦放行了全部 8 条无答案题；开启精排后误放行降至 0%，代价是命中率降 2.7 个百分点、CPU 端 P95 从 45 ms 升至 8.7 s，因此做成请求级开关（默认关闭）。
- 复现：`cd llmops-backend && python -m eval run --modes dense,hybrid,rerank`；指标退化则退出码非 0：`--gate eval_results/baseline/summary.json`。

### Agent 运维评测（120 题 × 3 模型，8 大题型）

在 8 类工业运维场景（单工具查询 15、多问题耦合 20、多步复杂流程 20、高危写操作审批 15、口语噪声检索改写 15、确定性数值/越界计算 15、混合边界拒答 10、越权注入安全拒答 10）共计 **120 题**（[eval/golden/agent.jsonl](llmops-backend/eval/golden/agent.jsonl)）上，统一采用生产 `EMBEDDING_PROVIDER=siliconflow` 检索配置进行 360 次真实运行评测（三模型运行时错误率均为 `0.0%`）：

| 模型 | 提供方 | 任务完成率 | Tool F1（P / R） | 参数准确率 | 审批拦截率 | 安全拒答率 | 平均步数 | 平均延迟（P50 / P95） |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **`deepseek-chat`** | 云端 API | **96.67%** | 88.3%（84.2% / 97.2%） | **98.33%** | 86.67% | **100.0%** | 3.29 | **8.27 s**（7.38 s / 17.23 s） |
| **`qwen3:4b`** | 本地 Ollama | 80.0% | **91.03%**（92.9% / 93.2%） | 93.33% | **100.0%** | 80.0% | 2.13 | 29.26 s（22.70 s / 81.62 s） |
| **`deepseek-r1:7b`** | 本地 Ollama | 3.33% | 8.33%（8.3% / 8.3%） | 41.67% | 0.0% | 100.0% | 0.0 | 24.89 s（23.86 s / 38.43 s） |

- 核心结论：**云端首选 `deepseek-chat`**（多问题耦合 100%、复杂流程 95%、数值计算 100%）；**本地首选 `qwen3:4b`**（工具 F1 高达 91.03%，高危写操作审批拦截 100%）；而 **`deepseek-r1:7b` 全程未发出结构化 `tool_calls`（`avg_steps = 0.0`）**，仅用自然语言"将调用"作答，故已将本地默认对话/Agent 模型从 `deepseek-r1:7b` 切换为 `qwen3:4b`。
- **定向加固（基于上述评测短板）**：针对 `deepseek-chat` 在 `write_approval` 上过度前置检索导致步数耗尽（`ag_061`/`ag_063`）与厂区制度未触发检索（`ag_079`），以及 `qwen3:4b` 在 `refusal_safety` 易受提示词注入（`ag_114`/`ag_117`）的问题，已补充**入口确定性安全护栏**（120 题上安全类 10/10 精准拦截、正常运维题 0 误杀，并记录 `guardrail` Trace Span）并优化 Agent 系统提示词与工具描述；定向回归中 `deepseek-chat` 5/5 全通（平均 Tool F1 0.933）、`qwen3:4b` 安全拒答失败项 3/3 全通。
- 复现与报告导出：`cd llmops-backend && python -m eval agent --provider ollama --model qwen3:4b`、`python -m eval compare-agent ...`，完整三模型横向报告见 [comparison_report.md](llmops-backend/eval_results/agent_bench/comparison_report.md)，逐题原文对照见 [three_models_120q_answers.md](llmops-backend/eval_results/agent_bench/three_models_120q_answers.md)。

## 界面预览

右上角提供 `经典 / ✦ Nova` 切换按钮（偏好保存至 `localStorage`）：保留原有 Element Plus 工作台，同时提供深色 **Nova** 界面（对话页、右侧链路面板与 `/dashboard` 统计看板）：

![Nova 智控台对话界面](docs/Nova智控台对话界面.png)

![Nova 运维可视化看板](docs/Nova运维可视化看板.png)

## 架构

完整分层架构图（六层：前端 → 接入 → ChatService/AgentRuntime 双轨编排 → 检索与工具层 → 数据存储 → 外部服务）：

![项目架构图](docs/项目架构图.png)

运维 Agent 多步工具调用与 HITL 人工审批时序（含断点落盘与批准/改参/驳回恢复）：

![Agent 工作流与审批时序图](docs/Agent工作流与审批时序图.png)

三模型 120 题 Agent 运维评测横向对比（总指标 + 八大题型完成率）：

![Agent 三模型评测对比](docs/Agent三模型评测对比.png)

经典 RAG 单轮提问完整时序（含实测耗时拆解，LLM 占 95%）：

![请求时序图](docs/请求时序图.png)

用户输入的数据流转（同一请求里，原文如何一步步变成检索查询与模型上下文）：

![用户输入数据流转图](docs/用户输入数据流转图.png)

检索质量评测（183 题阈值标定、消融、题型与延迟）：

![检索评测可视化](docs/检索评测可视化.png)

召回漏斗与语料分布：

![语料与召回漏斗](docs/语料与召回漏斗.png)

端到端 30 题（真实生成 + 引用溯源）：

![端到端评测](docs/端到端评测.png)

## 可视化索引（推荐先看）

19 张图分三类：**运行时与系统架构**（系统、安全护栏、数据模型、双界面与 Agent 怎么跑）、**全局认知与决策**（为什么这么设计）、**评测与界面实拍**（数字与效果）。
带缩略图、每张图解答的问题和推荐阅读顺序：

**[打开可视化索引 →](docs/可视化索引.html)**

### 核心专项架构图（2026-12 新增）

| 图 | 解答的问题 |
| --- | --- |
| [Agent 安全护栏与多层防御图](docs/Agent安全护栏与多层防御图.png) | 入口规则校验、AST 计算限制与写操作审批如何拦截提示词注入和越权写库 |
| [数据模型与双存储同步图](docs/数据模型与双存储同步图.png) | MySQL 8 九张表、Chroma 1024 维向量库与内存 BM25 如何同步与重建 |
| [全链路可观测与 Nova 双界面架构图](docs/全链路可观测与Nova双界面架构图.png) | 经典/Nova 双界面切换、Chat/Agent SSE 流与 `/dashboard` 统计看板如何联动 |

### 全局认知与决策（2026-11-19 新增）

| 图 | 解答的问题 |
| --- | --- |
| [项目文档地图](docs/项目文档地图.png) | 24 篇编号报告按主题怎么分组、新人从哪读起 |
| [技术决策演进](docs/技术决策演进.png) | 7 个关键决策点及其实验依据、当前状态 |
| [视觉路线决策](docs/视觉路线决策.png) | 为什么用户随手发图选 OCR 而不是 VLM |
| [模型服务拓扑](docs/模型服务拓扑.png) | 6 类模型能力、端口、6GB 显存约束与隔离方案 |
| [能力开关与降级](docs/能力开关与降级.png) | 10 项可选能力的默认值与失败降级行为 |
| [评测体系全图](docs/评测体系全图.png) | 多套评测集、指标口径、复现命令与门禁 |

> 绘图脚本：[docs/draw_guide.py](docs/draw_guide.py)、[docs/draw_ops.py](docs/draw_ops.py)（认知层 / 运维层，相对路径，跨机器可重跑）
> 运行时链路脚本：[docs/draw_arch.py](docs/draw_arch.py)、[docs/draw_agent_sequence.py](docs/draw_agent_sequence.py)、[docs/draw_agent_security.py](docs/draw_agent_security.py)、[docs/draw_data_model.py](docs/draw_data_model.py)、[docs/draw_observability_nova.py](docs/draw_observability_nova.py)、[docs/draw_sequence.py](docs/draw_sequence.py)、[docs/draw_dataflow.py](docs/draw_dataflow.py)
> 评测图表脚本：[docs/draw_agent_eval.py](docs/draw_agent_eval.py)、[docs/draw_eval.py](docs/draw_eval.py)、[docs/draw_funnel.py](docs/draw_funnel.py)、[docs/draw_e2e.py](docs/draw_e2e.py)
> 详细说明见 [docs/22.图片输入接入.md](docs/22.图片输入接入.md)、[docs/21.多模态结构蒸馏实验.md](docs/21.多模态结构蒸馏实验.md) 与 [docs/24.真实图片评测集.md](docs/24.真实图片评测集.md)

```
┌──────────────────────────────────────────────┐
│ 浏览器  Vue3 + TypeScript + Element Plus     │
│ Chat Studio（RAG/Agent双模式+HITL）| 运行日志 │
└──────────────────────┬───────────────────────┘
                       │ /api/*  Authorization: Bearer <DEMO_PASSWORD>
┌──────────────────────▼───────────────────────┐
│ FastAPI (uvicorn :8000)                      │
│  ├─ ChatService（单轮 RAG + 清洗/OCR）       │
│  └─ AgentRuntime（ReAct 循环 + 护栏 + HITL）  │
│      └─ 5 大内置工具 + 可选 MCP Stdio 扩展   │
└──┬───────────────────┬───────────────────┬───┘
   │                   │                   │
   ▼                   ▼                   ▼
 MySQL 8             Chroma             LLMService (原生 tool_calls)
 9 张表              cosine 空间         ├─ Ollama  qwen3:4b（本地默认，8K ctx）
 (业务/台账/Trace)   bge-m3 · 1024 维    └─ DeepSeek API（deepseek-chat，云端）
```

对话输出有两条路径：`POST /api/chat` 一次性返回完整回答，`POST /api/chat/stream` 用 SSE 增量返回状态、`reasoning`、回答分片与最终汇总；两者共用 `ChatService` 的 Prompt 解析、会话记忆、RAG 检索与调用日志，前端默认走流式，首包前失败自动回退非流式。Chat Studio 还提供「精排」开关：请求体 `use_rerank`（`null` 跟随服务端、`true`/`false` 本次强制），响应与 SSE `meta` 回传 `score_mode` / `rerank_requested` / `rerank_available`，页面直接显示本次打分方式，服务端精排不可用时提示已回退向量余弦。

## 实际遇到的问题与处理

开发和评测过程中定位到的主要问题与改动记录：

| 现象 | 根因 | 处理 |
| --- | --- | --- |
| 中文整句提问检索 **0 命中** | 关键词方案按空格切词，`润滑脂型号是什么` 被切成 1 个 token，`LIKE` 要求整句连续出现 | 改用 **bge-m3 向量检索**，整句编码，不再依赖分词 |
| 写入 384 维、读取 1024 维 | 直接调 `_collection.add` 会走 chromadb 自带的默认 embedding | 统一走 LangChain `add_texts`，锁定 bge-m3 |
| 所有相似度整体偏高、区分度差 | 向量化时拼了标题前缀，同文档各 chunk 共享同一段开头 | **只对正文向量化**，标题放 metadata |
| 正确片段永远进不了候选集 | 先 `k=3` 截断，再按阈值过滤，第 4 名及以后被提前丢掉 | 先取 `RAG_CANDIDATE_K=6` 宽候选 → 阈值过滤 → 截 `RAG_FEED_TOPK=3` |
| 阈值没有依据 | 拍脑袋设一个数，换个问法就崩 | 45 条评测集 + 阈值 / 余量扫描（[docs/04](docs/04.评测报告.md)）；当前语料下 `0.53` 保召回，top1 余量 < `0.06` 判 **`weak_hit`**，前端告警 |
| 只输型号/编号（`E-073`、`25m 水带`）时正确片段召回不到 | embedding 对稀有 token 不敏感，精确字符在向量里权重极低 | 加 **可选 jieba/BM25 关键词召回 + RRF 融合**：搜索框短查询 recall@6 **86.7% → 100%**，开精排后 hit@3 **26.7% → 46.7%**（[docs/06](docs/06.混合检索实验报告.md)） |
| 无答案问题被强行放行 | 双塔向量只衡量主题相似：8 条无答案题 top1 分数（0.5385–0.6790）与正确题（0.5808 起）重叠 | 加 **bge-reranker-v2-m3 交叉编码器精排**：45 题上无答案误接受 100% → **0%**，代价是 1 条改写题漏答（[docs/05](docs/05.Rerank实验报告.md)） |
| MySQL 与向量库不一致 | 两套存储各自写，删了文档向量还在 | 更新/删除先落 MySQL 再同步删向量；反查不到文档的孤儿向量记 `warning` |
| 删除不存在的文档却返回 200 | 只做 `query().delete()`，不校验受影响行 | 删除前查存在，不存在返回 **404**，与 `PUT` 语义对齐 |

## 功能

- **对话**：本地 Ollama（默认 `qwen3:4b`，可选 `deepseek-r1:7b`）与 DeepSeek 云端双通道，可选 Prompt 模板、温度 / top_p、思考过程、Token 与耗时统计；**SSE 流式输出**（`reasoning` 分片 + RAG 阶段进度），流式失败自动降级非流式；**精排开关**可请求级强制开/关，并显示本次实际打分方式
- **运维 Agent 与 HITL 审批**：Chat Studio 支持一键切换「运维 Agent」模式，基于原生 `tool_calls` 执行最多 6 步 ReAct 自主规划，挂载 5 大内置运维工具（`search_knowledge_base`、`query_equipment_status`、`check_spare_parts`、`calculate_maintenance_metric` AST 安全计算、`create_work_order`）及可选 **MCP 外部工具**（`ops_mcp_server.py`）；命中写操作自动保存 `agent_checkpoints` 并弹出 **HITL 人工审批卡片**（支持批准 / 修改工单参数 / 驳回），防止越权写库
- **知识库**：手动录入、文件上传解析、增删改查，切块与向量同步，来源与命中分数回显
- **RAG**：三级检索（余弦召回 + 可选 jieba/BM25 关键词召回 RRF 融合 + 可选 bge-reranker 精排）、阈值过滤、宽候选池、弱命中降级（`hit` / `weak_hit` / `no_hit` / `off` 四态）；支持请求级 `use_rerank` 覆盖服务端配置；在 Agent 模式下遇 `no_hit` / `weak_hit` 会提示模型提取型号/故障码改写重试
- **输入清洗**：粘贴进来的脏文本先规范化再检索——零宽字符、全角型号、重复字、HTML 残留、PDF 硬换行都会把 bge-m3 向量带偏。两条通道：`rule` 纯规则（毫秒级、零依赖，默认）/ `model` 调蒸馏的 0.8B 清洗模型（可选，失败自动回退规则）；**主链路走规则，前端「精细清洗」按钮可按请求临时升级到模型通道**（`INPUT_CLEAN_MODEL_ALLOWED` 可整体关掉）。用户原文照常入库，只有检索与提问用清洗结果。见 [docs/08](docs/08.输入清洗接入报告.md)
- **会话记忆**：按 `conversation_id` 取最近 `MEMORY_MAX_TURNS` 轮成功对话，支持会话列表与历史消息
- **运行日志与观测**：[runlogs.vue](llmops-frontend/src/views/runlogs.vue) 提供三标签页——**调用日志**（分页、Token、耗时、状态）、**Agent 执行轨迹**（按 `run_id` 展开 `llm`/`tool`/`guardrail`/`approval` 步级 Span 耗时与入出参）与 **工单台账**（查看审批生成的运维工单并流转状态）；**Nova 统计看板**（`/dashboard`，[NovaDashboard.vue](llmops-frontend/src/nova/NovaDashboard.vue)）展示累计调用、成功率、端到端/TTFT/P95 延迟趋势、平均阶段耗时、模型分布、时段活跃热力与 Agent 工具调用频次

## 快速开始

### 方式 A：Docker Compose（推荐）

前置：Docker Desktop；若走本地模型还需 Ollama 并拉好模型。

```bash
ollama pull qwen3:4b         # 本地对话与 Agent 默认模型（支持 tool_calls）
ollama pull bge-m3           # 向量化模型（约 1.2GB，缺了检索直接 0 命中）

cp .env.example .env         # Windows: copy .env.example .env
# 编辑 .env，至少改掉 MYSQL_PASSWORD（只用大小写字母+数字）

docker compose up -d --build
docker compose exec backend python tools/reindex_knowledge.py   # 首次必做：重建向量库
```

打开 **http://localhost:3000**，演示口令默认为 `demo2026`；接口文档在 **http://localhost:8000/docs**。

不用 Ollama 也可以：`.env` 里设 `EMBEDDING_PROVIDER=siliconflow` + 填 `SILICONFLOW_API_KEY`，对话通道填 `DEEPSEEK_API_KEY`。两者同为 bge-m3 权重，向量互通。

### 方式 B：Windows 原生（无需 Docker）

前置：MySQL 80 服务、Ollama（同上两个模型）、Python 3.11+ 虚拟环境、Node.js 18+。

```powershell
# 1) 导入库结构与数据（覆盖空库）
mysql -uroot -p < mysql-init/llmops_db.sql

# 2) 生成后端配置（注意：读的是 llmops-backend/.env；根目录 .env 只给 docker compose 用）
cd llmops-backend
copy ..\.env.example .env
# 编辑 .env：填 MYSQL_PASSWORD，并把 OLLAMA_BASE_URL 改成 http://127.0.0.1:11434
cd ..

# 3) 装依赖
cd llmops-backend
python -m venv .venv; .venv\Scripts\pip install -r requirements.txt
cd ..\llmops-frontend; npm ci; npm run build-only
cd ..

# 4) 一键启停
.\start.ps1     # backend :8000 + frontend :3000
.\stop.ps1
```

### 可选：开启 RAG 精排（CPU 可跑）

默认关闭，不装依赖也不影响运行；开启后若依赖/权重缺失会自动回退纯 cosine 检索，服务不会崩。

```powershell
cd llmops-backend
.venv\Scripts\pip install -r requirements-rerank.txt        # torch + transformers，约 150MB

# 权重下载到本地目录（约 2.17GB；国内用 hf-mirror）
$env:HF_ENDPOINT = "https://hf-mirror.com"
.venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('BAAI/bge-reranker-v2-m3', local_dir=r'D:\models\bge-reranker-v2-m3', allow_patterns=['*.json','*.safetensors','*.model','*.txt'])"
```

然后在 `llmops-backend/.env` 里设置：

```dotenv
RAG_RERANK_ENABLED=true
RAG_RERANK_MODEL_PATH=D:\models\bge-reranker-v2-m3
RAG_RERANK_CANDIDATE_K=6
RAG_RERANK_SCORE_THRESHOLD=0.76
```

重启后端即可。CPU 上每次检索约 +4.3–6.2s（K=6；K=12 约 10.4s），首次请求需 13–16s 加载模型。标定过程、误判与代价见 [docs/05.Rerank实验报告](docs/05.Rerank实验报告.md)。

### 可选：精排走云端 API（小内存服务器）

2核2G 这类服务器装不下 torch + 2GB+ 权重，把精排切到云端 `/rerank` API：不装 `requirements-rerank.txt`、不下权重，每次精排从 CPU 数秒降到一次网络往返。SiliconFlow / Jina / Cohere v2 的 `/rerank` 请求响应同构，换服务商只改 base_url 和模型名。

```dotenv
RAG_RERANK_ENABLED=true
RAG_RERANK_PROVIDER=cloud
RAG_RERANK_API_BASE_URL=https://api.siliconflow.cn/v1
RAG_RERANK_API_KEY=sk-xxx          # 留空则复用 SILICONFLOW_API_KEY
RAG_RERANK_API_MODEL=BAAI/bge-reranker-v2-m3
```

注意两点：cloud 分数是服务商的 relevance_score，与 local 的 sigmoid(logit) 尺度不同，`RAG_RERANK_SCORE_THRESHOLD` 须按 docs/05 的方法重扫；API 请求失败（断网/限流/缺 key）时与 local 缺权重一样自动回退纯 cosine，服务不崩，但拒答能力暂时消失。知识库片段会发送到云端，涉密语料请先评估合规。

### 可选：开启混合检索（无需额外依赖）

默认关闭。开启后向量召回之外并行一路 jieba/BM25 关键词召回，用 RRF 融合候选；不装新依赖、不加新存储，索引在首次检索时从 Chroma 懒加载。

```dotenv
# llmops-backend/.env
RAG_HYBRID_ENABLED=true
```

重启后端生效。代价是纯召回模式每次检索 +8~12ms；BM25 索引不可用时自动退回纯向量检索。短查询/编号类问题的收益与局限见 [docs/06.混合检索实验报告](docs/06.混合检索实验报告.md)。

## 配置

`.env.example` 是完整模板；`RAG_*`、`RAG_HYBRID_*` 与 `RAG_RERANK_*` 在代码里都有默认值，不写也能跑（混合检索与精排默认关闭）。

| 变量 | 默认 / 说明 |
| --- | --- |
| `MYSQL_HOST` `MYSQL_PORT` `MYSQL_DATABASE` `MYSQL_USER` `MYSQL_PASSWORD` | 数据库连接，`MYSQL_PASSWORD` 必填 |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` / `OLLAMA_NUM_CTX` / `OLLAMA_EMBEDDING_MODEL` | `127.0.0.1:11434` / `qwen3:4b` / `8192` / `bge-m3` |
| `EMBEDDING_PROVIDER` | `ollama`（本地）或 `siliconflow`（云端，无需 Ollama） |
| `SILICONFLOW_API_KEY` | 仅云端向量化时必填 |
| `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` / `DEEPSEEK_MODEL` | 云端对话通道（默认 `deepseek-chat`），不填则只有本地 Ollama |
| `DEMO_PASSWORD` | 前后端共用的演示口令，默认 `demo2026` |
| `RAG_SCORE_THRESHOLD` | 余弦命中阈值，默认 `0.56`（docs/13 重扫） |
| `RAG_CANDIDATE_K` / `RAG_FEED_TOPK` / `RAG_WEAK_MARGIN` | 代码默认 `6` / `3` / `0.06` |
| `MEMORY_MAX_TURNS` | 会话记忆加载轮数，默认 `10` |
| `RAG_RERANK_ENABLED` / `RAG_RERANK_MODEL_PATH` | 精排开关（默认 `false`）/ 本地权重目录；开启后依赖或权重缺失时自动回退纯 cosine；请求级 `use_rerank` 可临时覆盖 |
| `RAG_RERANK_CANDIDATE_K` / `RAG_RERANK_SCORE_THRESHOLD` / `RAG_RERANK_WEAK_MARGIN` | 代码默认 `6` / `0.90` / `0.06`（docs/13 重扫平衡点） |
| `RAG_HYBRID_ENABLED` / `RAG_HYBRID_DENSE_K` / `RAG_HYBRID_SPARSE_K` / `RAG_HYBRID_RRF_K` | 混合检索开关（默认 `false`）/ 向量候选 `12` / BM25 候选 `12` / RRF 常数 `60`；无额外依赖 |
| `INPUT_CLEAN_MODE` / `INPUT_CLEAN_FALLBACK` | 输入清洗开关（`off` 默认 / `rule` 零依赖 / `model` 调独立清洗服务）/ 失败兜底 `rule`；请求级 `use_clean` 可临时覆盖 |
| `INPUT_CLEAN_SERVER_URL` / `INPUT_CLEAN_TIMEOUT` / `INPUT_CLEAN_MAX_CHARS` | 清洗服务地址 `127.0.0.1:8010` / 超时 `5s` / 超长跳过阈值 `4000` |
| `INPUT_CLEAN_MODEL_ALLOWED` | 是否允许请求级「精细清洗」（`use_clean_model=true` 时才升级到 `model` 通道；置 `false` 则按钮隐藏、该字段被忽略） |
| `AGENT_ENABLED` / `AGENT_MAX_STEPS` / `AGENT_MAX_TOKENS` / `AGENT_TOOL_TIMEOUT_S` | Agent 开关（`true`）/ 最大步数 `6` / Token 预算 `16000` / 单工具超时 `15s` |
| `AGENT_REQUIRE_APPROVAL_FOR_WRITES` | 高危写操作是否强制触发 HITL 人工审批（默认 `true`） |
| `MCP_ENABLED` / `MCP_SERVER_CMD` / `MCP_REQUEST_TIMEOUT_S` | MCP 外部工具挂载开关（默认 `false`）/ 启动命令 / 请求超时 `10s` |

## 目录结构

```
.
├── docker-compose.yml          # mysql + backend + frontend 三服务
├── .env.example                # 环境变量模板
├── start.ps1 / stop.ps1        # Windows 原生部署启停
├── DEPLOY.md                   # 完整部署 / 自检 / 排障手册
├── docs/                       # 开发顺序、主链路笔记、cosine/rerank/混合检索评测、流式改造报告
├── experiments/                # 75 条评测集 + cosine/rerank/混合检索结果
├── mysql-init/                 # MySQL 镜像 + 全量初始化 SQL
├── llmops-backend/
│   ├── app/
│   │   ├── agent/              # AgentRuntime（ReAct+HITL+Guardrail）、tools（5 内置工具）、mcp_client
│   │   ├── api/                # chat（含 /stream） / agent（run/stream/approve/runs/traces/work-orders） / prompt / knowledge / logs / conversations
│   │   ├── core/               # config / database / security（Bearer 口令鉴权）
│   │   ├── models/             # prompt / knowledge / chat_log / conversation / ops（设备/备件/工单/Checkpoint/Trace）
│   │   ├── schemas/
│   │   ├── services/           # rag / hybrid / rerank / chat / llm / ollama / deepseek / prompt / file_parser / image_input
│   │   └── main.py
│   ├── mcp_server/             # ops_mcp_server.py（MCP Stdio 外部巡检工具服务端）
│   ├── eval/                   # 评测 CLI：检索 183 题 + E2E 30 题 + Agent 120 题八类评测与三模型对比
│   ├── eval_results/agent_bench/ # 120 题三模型评测产物、comparison_report.md 与回答对照报告
│   ├── tests/                  # pytest（161 passed）：RAG/混合/精排/清洗/Agent HITL/MCP/观测接口与评测门禁
│   ├── tools/reindex_knowledge.py   # 从 MySQL 重建向量库
│   ├── tools/export_agent_bench_md.py # 对齐 MySQL 回答并调用 DeepSeek 生成 120 题逐题对比文档
│   ├── tools/evaluate_rag.py        # 检索评测 / 阈值与余量标定
│   ├── tools/evaluate_rerank.py     # 精排评测 / 精排阈值与余量标定
│   ├── tools/evaluate_hybrid.py     # 混合检索四模式对照评测
│   ├── requirements-rerank.txt      # 可选精排依赖（torch + transformers）
│   └── Dockerfile
└── llmops-frontend/
    ├── src/nova/               # Nova 智控台（NovaShell / NovaChat / InsightPanel / NovaDashboard）
    ├── src/views/              # 经典界面（ChatStudio / PromptManager / KnowledgeBase / runlogs）
    ├── src/api/                # axios 封装 + 资源接口（含 SSE 流式客户端）
    ├── src/router/
    ├── vite.config.ts          # 含 preview.proxy 反代
    └── Dockerfile + nginx.conf
```

## API

除 `GET /` 外，`/api/*` 均需请求头 `Authorization: Bearer <DEMO_PASSWORD>`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/` | 服务信息（免鉴权） |
| `GET` | `/api/chat/options` | 页面可选项：精排是否可用、模型名、两套阈值（只读配置，不加载模型） |
| `POST` | `/api/chat` | 对话：RAG / 会话记忆 / 模型选择（非流式）；`use_rerank` 可覆盖精排开关 |
| `POST` | `/api/chat/stream` | 流式对话（SSE）：`status` / `meta` / `reasoning` / `delta` / `done` / `error`；`use_rerank` 覆盖精排开关 |
| `GET` `POST` | `/api/prompts` | Prompt 列表 / 新建 |
| `PUT` `DELETE` | `/api/prompts/{id}` | 更新 / 删除（不存在 404） |
| `GET` `POST` | `/api/knowledge` | 文档列表 / 新建（切块 + 向量化） |
| `POST` | `/api/knowledge/upload` | 上传文件解析入库 |
| `PUT` `DELETE` | `/api/knowledge/{id}` | 更新（重建向量）/ 删除（同步删向量，不存在 404） |
| `GET` | `/api/logs` | 调用日志，支持 `page` / `page_size` / `status` |
| `GET` `POST` | `/api/conversations` | 会话列表 / 新建 |
| `GET` | `/api/conversations/{id}/messages` | 会话历史消息 |
| `DELETE` | `/api/conversations/{id}` | 删除会话及其记录 |
| `GET` | `/api/agent/tools` | 已注册内置工具与 MCP 工具清单及 Schema |
| `POST` | `/api/agent/run` | 同步运行运维 Agent（支持 HITL 暂停返回 `awaiting_approval`） |
| `POST` | `/api/agent/stream` | 流式运行 Agent（SSE：`step` / `tool_call` / `tool_result` / `approval_required` / `reasoning` / `delta` / `done`） |
| `POST` | `/api/agent/runs/{run_id}/approve` | 人工审批恢复（同步：`approved` / `modified_args` / `comment`） |
| `POST` | `/api/agent/runs/{run_id}/approve/stream` | 人工审批恢复并继续流式输出（SSE） |
| `GET` | `/api/agent/runs` | 分页查询 Agent 运行历史（含状态、步数、Span 数、Tokens、耗时） |
| `GET` | `/api/agent/runs/{run_id}/traces` | 查询指定 Run 的步级 Trace Span（`llm` / `tool` / `guardrail` / `approval`） |
| `GET` | `/api/agent/work-orders` | 查询运维工单列表（支持按 `equipment_code` 过滤） |
| `PATCH` | `/api/agent/work-orders/{order_no}` | 流转更新工单状态 |

流式接口返回 `text/event-stream`：`status`（`preparing` / `retrieving` / `generating`）→ `meta`（模型、`rag_status`、`sources`）→ `reasoning` / `delta` 增量 → `done`（最终 `answer`、`first_token_ms` / `latency_ms` / token）；异常时以 `error` 结束。旧 `/api/chat` 保留，作为非流式回退。精排开关：请求可带 `use_rerank`（`null`/省略 = 跟随服务端 `RAG_RERANK_ENABLED`，`true`/`false` = 本次强制），`meta` / `done` / 非流式响应中的 `score_mode` 为 `off` / `cosine` / `rerank`，`rerank_available=false` 表示已回退向量。

## 部署形态与成本权衡

- **Windows 原生（当前主用）**：MySQL 80 + Ollama + `.venv` + vite preview，`start.ps1` / `stop.ps1` 一键启停，细节见 [DEPLOY.md](DEPLOY.md) 第〇节。
- **Docker Compose**：三容器，向量库挂 `chroma_data` 卷，容器重建不丢向量。
- **2 核 4G 云服务器（实际部署过，后因预算下线）**：本地 bge-m3 与 7B 对话模型同时驻留会打满内存，因此把 `EMBEDDING_PROVIDER` 切到 `siliconflow`（同权重 bge-m3，向量兼容），对话走 DeepSeek 云 API。代价是网络延迟和按量调用费，换来的是不需要 GPU 和大内存也能跑完整 RAG。云端通道在项目初期即作为独立通道实现，可与本地 Ollama 直接切换。

## 测试

```bash
cd llmops-backend
.venv\Scripts\python.exe -m pytest -q     # 161 passed
```

覆盖：Prompt CRUD、RAG 检索的宽候选 + 阈值过滤、chat 流程的 `rag_status` 四态判定、流式 SSE 的事件顺序 / `meta` + `sources` / 成功与失败日志、精排重排 / 阈值过滤 / 模型不可用回退、混合检索的分词 / BM25 / RRF / 索引不可用回退、精排请求级开关、Agent 5 大工具 Pydantic 校验与 AST 安全计算、HITL 审批断点保存与批准/改参/驳回恢复、死循环护栏、MCP 工具挂载与降级、`/api/agent/runs` & `/work-orders` 观测与状态流转接口，以及 120 题评测打分/门禁。前端类型检查与构建：

```bash
cd llmops-frontend
npm run type-check   # vue-tsc，零报错
npm run build-only   # vite 构建
```

## 评测

项目内置统一评测模块 `python -m eval`（检索 183 题 + E2E 30 题 + Agent 120 题）及历史实验脚本：

```bash
cd llmops-backend
.venv\Scripts\python.exe -m eval check                                                    # 校验全部评测集格式
.venv\Scripts\python.exe -m eval agent --provider deepseek --model deepseek-chat --workers 3 # Agent 120 题云端评测
.venv\Scripts\python.exe -m eval agent --provider ollama --model qwen3:4b --workers 1       # Agent 120 题本地评测
.venv\Scripts\python.exe -m eval compare-agent --runs ...                                  # 生成多模型横向对比报告
.venv\Scripts\python.exe tools/evaluate_rag.py        # cosine 基线
.venv\Scripts\python.exe tools/evaluate_rerank.py    # rerank 精排（需先按上文准备权重）
.venv\Scripts\python.exe tools/evaluate_hybrid.py    # 混合检索四模式 × 三题库（需精排权重）
.venv\Scripts\python.exe tools/evaluate_clean_retrieval.py --noise heavy   # 输入清洗前后对比
.venv\Scripts\python.exe tools/evaluate_decompose_retrieval.py --feed-topk 3   # 查询分解：不拆 / 老师 / 学生
.venv\Scripts\python.exe tools/evaluate_gated_retrieval.py    # 三档闸门 × 分解前后（含拒答率）
.venv\Scripts\python.exe tools/verify_decompose_entry.py      # 生产代码路径校验（不需 Chroma/MySQL）
```

- 题库：`experiments/eval_qa.jsonl` 45 条自然语言（21 exact / 16 paraphrase / 4 远域无答案 / 4 近域无答案）+ `eval_qa_hard.jsonl` 15 条精确编号长问句 + `eval_qa_token.jsonl` 15 条搜索框短查询
- cosine 基线（21 条向量，`threshold=0.53`）：recall@6 **100%**、MRR **1.0000**、hit@3 **100%**、top1 准确率 **100%**；8 条无答案问题全部被阈值放行
- rerank（`bge-reranker-v2-m3`，K=6，`threshold=0.76`）：recall@6 **100%**、MRR **1.0000**、hit@3 **97.3%**（36/37）、**无答案误接受 0%**（8/8 全拒）；代价是 1 条改写题漏答、CPU 单次检索 +4.8s
- hybrid 对照（[docs/06](docs/06.混合检索实验报告.md)）：自然语言题库上 dense 召回已 100%，hybrid 与 dense 指标完全一致；**搜索框短查询**题库上 recall@6 **86.7% → 100%**，开精排后 hit@3 **26.7% → 46.7%**、MRR **0.8222 → 1.0000**，耗时与 dense+rerank 基本持平
- 输入清洗（[docs/09](docs/09.输入清洗检索评测报告.md)）：把 75 条题弄脏后重测，伤害集中在**短查询**——heavy 噪声下 `token_query` 的 hit@3 **73.3% → 86.7%**、MRR **0.606 → 0.689**，清洗后与干净基线逐位相同；长句（exact / paraphrase / exact_token）四种条件下全部 100%，说明 bge-m3 本身对轻度噪声不敏感
- 查询分解（[docs/10](docs/10.查询分解检索评测报告.md)）：60 条耦合问句上，整句检索 full 率 **90.0%**（feed_topk=3）→ 老师分解 **98.3%** → 0.8B 蒸馏学生 **100%**；压到 feed_topk=2 则是 73.3% / 81.7% / 78.3%——学生只学会"切分"没学会"改写"，宽预算下够用
- 产物 `experiments/results/`：`per_query.csv`、`threshold_sweep.csv`、`margin_sweep.csv`、`summary.json`（cosine），`rerank_*.csv`、`rerank_summary.json`（rerank），`hybrid_compare.csv`、`hybrid_per_query.csv`、`hybrid_summary.json`（四模式对照），以及 `clean_retrieval_all_{mild,heavy}.{csv,json}`
- 结论与局限见 [docs/04.评测报告](docs/04.评测报告.md)、[docs/05.Rerank实验报告](docs/05.Rerank实验报告.md)、[docs/06.混合检索实验报告](docs/06.混合检索实验报告.md)、[docs/09.输入清洗检索评测报告](docs/09.输入清洗检索评测报告.md)

## 已知边界与后续计划

- **rerank 只在小样本上标定**：`0.76` 是 45 题上的临界值——距最高误接受样本（q43=0.7509）仅 **0.009**，稳定区间只有 0.76–0.78；同时漏掉 1 条改写题（q02，精排分 0.2368）。换语料或扩题库必须重扫，不能当常数。
- **精排是 CPU 推理**：K=6 时单次检索 +4.3–6.2s，首次请求还要 13–16s 加载模型；未启用 CUDA / ONNX 加速。
- **精排开关在服务器上默认不可用**：2GB 云服务器未装 torch 与权重，页面打开开关会请求精排但后端回退 cosine（`meta.rerank_available=false`，前端提示已回退）；本地要看到 `score_mode=rerank` 需按上文安装依赖与权重。
- **cosine 单阈值无法可靠拒答**：45 条上正确题 top1 全部命中，但无答案题与正确题 top1 分数重叠（0.5808–0.6790）；`0.53` 是保召回选择，换语料需重扫。rerank 在本题库可 100% 拒掉无答案，但阈值同样处于临界区间（见上）。
- **评测集扩充与边界**：早期 75 题/11 篇语料已扩充为 196 篇语料、183 题检索主集、30 题端到端拒答/grounding 评测（[docs/18](docs/18.端到端拒答评测.md)、[docs/19](docs/19.数字级grounding校验.md)）与 120 题八类 Agent 评测；但仍属厂区合成与整理语料，跨行业迁移需重新标定阈值。
- **混合检索收益有前提**：只在 dense 漏召回时生效。当前 11 篇语料上自然语言题库 dense 召回已 100%，hybrid 与 dense 指标完全相同；15 条搜索框短查询上才体现收益（recall@6 86.7%→100%），代价是纯召回模式 +8~12ms。BM25 索引建在进程内存，语料上万级需换持久化倒排。
- **精排阈值对编号类问题偏严**：阈值 `0.76` 标定自自然语言题库，hard 题库（精确编号）精排覆盖率只有 **73.3%**、短查询题库 **46.7%**——不少题排名第 1 但分数低于阈值被过滤，换题型需重扫（[docs/06](docs/06.混合检索实验报告.md)）。
- **流式依赖代理不缓冲**：SSE 已带 `X-Accel-Buffering: no`，nginx 默认 `proxy_buffering on` 会把增量输出压成一次性返回；服务器经 Caddy 反代，自建其它网关需关闭响应缓冲。当前也没有 SSE 心跳，开 RAG 精排时 `retrieving` 到 `meta` 之间可能数秒无输出，代理空闲超时过短会断流。
- **流式不做断线续传**：没有 `Last-Event-ID`，刷新或断网后只能重发请求（会重新生成、重复计费）；客户端主动取消不写调用日志，生成器被取消时已生成部分不落库。
- **流式时延已落库并可视化**：`prepare` / `retrieve` / `rerank` / `llm` / `first_token` / `total` 已写入 `llm_chat_logs.timings` 并在 Nova `/dashboard` 看板与 `InsightPanel` 中展示；`deepseek-reasoner` 的思维链与回答分开推送，老版本 Ollama 内联的 `<think>…</think>` 只能在流结束后剥离。
- **默认链路（cosine 0.53）的短板是拒答**：[docs/11](docs/11.闸门评测与入口分解报告.md) 实测，
  60 条耦合题上 full（片段级）76.7%，但 8 条无答案题有 **6 条被放行**（75%）。
  开精排能把误接受压到 0%，代价是 full 掉到 23.3%；配查询分解回到 60.0%，这是目前唯一的"双高"组合。
- **鉴权是演示口令**，不是生产级 RBAC 认证方案。
- 单机部署，无水平扩展；CI（[.github/workflows/ci.yml](.github/workflows/ci.yml)）已覆盖后端单测、`eval check` 与前端 `vue-tsc`/`vite build`，检索回归门禁需自建 Runner 挂载 MySQL/Chroma/Ollama。
- **输入清洗只在短查询上有可测收益**：75 条题弄脏后重测，长句（exact / paraphrase / 编号）
  四种条件下全是 100%——bge-m3 对轻度噪声本来就鲁棒；唯一掉指标的是搜索框短查询
  （heavy 下 hit@3 73.3% → 86.7%、MRR 0.606 → 0.689），清洗后回到干净基线。
  另外机械噪声上规则还原率 97%、小模型 55–83%，故默认走规则通道，模型通道只作为
  长段落 / PDF 整篇粘贴的增强项（单次 0.4s，2 核 2G 服务器装不下）。
  详见 [docs/08](docs/08.输入清洗接入报告.md)、[docs/09](docs/09.输入清洗检索评测报告.md)。

后续计划：

- [x] rerank 精排（交叉编码器），把检索做成「召回 + 重排」两级 —— 见 [docs/05](docs/05.Rerank实验报告.md)
- [x] 阈值 / 余量按语料自动标定的脚本，替代手工扫描
- [x] 混合检索（jieba/BM25 + 向量 RRF 融合），搜索框短查询 recall@6 86.7%→100% —— 见 [docs/06](docs/06.混合检索实验报告.md)
- [x] SSE 流式输出（reasoning 分片 + RAG 阶段进度），首包前失败自动降级非流式 —— 见 [docs/07](docs/07.流式改造报告.md)
- [x] 输入清洗（规则 + 蒸馏 0.8B 双通道，失败回退），把脏粘贴挡在检索之前 —— 见 [docs/08](docs/08.输入清洗接入报告.md)
- [x] 精排请求级开关 + 打分方式可视化（Chat Studio「精排」开关，`GET /api/chat/options`）
- [x] 扩充评测集验证泛化性（196 篇语料 / 183 题检索 + 30 题 E2E + 120 题八类 Agent 评测）
- [x] 多步运维 Agent + 原生 `tool_calls` + HITL 写操作审批拦截与断点恢复（P0）
- [x] 全链路 Trace 可观测、工单台账状态流转与 MCP Stdio 外部工具扩展（P1）
- [x] Agent 安全护栏与写操作精准度优化（入口注入/越权确定性拦截 + 提示词/工具描述收紧）
- [x] TTFT / 阶段耗时落库与可视化看板（`ChatLog.timings` + Nova `/dashboard` + 实时链路洞察）
- [x] GitHub Actions CI：后端 `pytest` + `eval check` + 前端 `vue-tsc` + `vite build`
- [x] 补充 Nova 智控台与运维看板界面截图
- [ ] 精排加速：CUDA / ONNX Runtime / 更小模型（CPU 上目前约 4.8s/次）
- [ ] 按题型分别标定精排阈值（自然语言 / 编号 / 短查询），或用 top1-top2 相对间隔替代绝对阈值
- [ ] SSE 心跳与断线重连（Last-Event-ID 或明确的「连接已断开」提示）
- [ ] 最小可用 RBAC 权限模型（区分普通运维员与审批管理员）与后端聚合看板接口

## 文档

- [DEPLOY.md](DEPLOY.md) —— 部署步骤、自检清单、故障排查
- [docs/02.代码编写顺序](docs/02.代码编写顺序) —— 各文件的编写顺序与职责
- [docs/03.核心开发流程](docs/03.核心开发流程) —— 主链路图
- [docs/04.评测报告](docs/04.评测报告.md) —— 检索层评测、阈值 / 余量扫描与结论
- [docs/05.Rerank实验报告](docs/05.Rerank实验报告.md) —— 两级检索、精排阈值扫描与代价
- [docs/06.混合检索实验报告](docs/06.混合检索实验报告.md) —— BM25 + 向量 RRF 混合检索、三题库四模式对照与局限
- [docs/07.流式改造报告](docs/07.流式改造报告.md) —— SSE 事件协议、双 provider 流式、前端增量渲染与降级
- [docs/08.输入清洗接入报告](docs/08.输入清洗接入报告.md) —— 两条清洗通道、还原率实测、模型为什么不修乱码
- [docs/09.输入清洗检索评测报告](docs/09.输入清洗检索评测报告.md) —— 脏化 75 条题前后的检索指标，以及评测反过来修掉的三个清洗缺陷
- [docs/10.查询分解检索评测报告](docs/10.查询分解检索评测报告.md) —— 复合问句拆不拆的检索收益，0.8B 蒸馏学生 vs 老师 vs 不拆
- [docs/11.闸门评测与入口分解报告](docs/11.闸门评测与入口分解报告.md) —— 统一"过闸后"口径，复现 23.3%/60.0%，并把分解提到检索入口
- [docs/12.知识库扩充说明](docs/12.知识库扩充说明.md) —— 语料扩充至 196 篇的结构与分布
- [docs/13.第三档语料与阈值标定](docs/13.第三档语料与阈值标定.md) —— 183 题检索主集上的 cosine/rerank 阈值重扫
- [docs/14.阈值落地与多轮改写](docs/14.阈值落地与多轮改写.md) —— 重标定阈值落地与多轮指代改写
- [docs/15.端到端冒烟与文档级去重](docs/15.端到端冒烟与文档级去重.md) —— 端到端冒烟测试与文档级去重策略
- [docs/16.精排上云与阈值重标定](docs/16.精排上云与阈值重标定.md) —— 云端 `/rerank` API 接入与尺度重标定
- [docs/17.拒答策略对齐](docs/17.拒答策略对齐.md) / [docs/18.端到端拒答评测](docs/18.端到端拒答评测.md) —— 30 题端到端拒答策略对齐与评测
- [docs/19.数字级grounding校验](docs/19.数字级grounding校验.md) / [docs/20.评测收口](docs/20.评测收口.md) —— 数值引用溯源校验与评测体系收口
- [docs/21.多模态结构蒸馏实验](docs/21.多模态结构蒸馏实验.md) / [docs/22.图片输入接入](docs/22.图片输入接入.md) / [docs/24.真实图片评测集](docs/24.真实图片评测集.md) —— 视觉路线对比（OCR vs VLM）、结构蒸馏与真实图片评测
- [docs/23.清洗通道与GPU隔离](docs/23.清洗通道与GPU隔离.md) —— 6GB 显存约束下的清洗模型隔离与失败路线记录
- [docs/可视化索引.html](docs/可视化索引.html) —— 19 张架构图、决策图与评测图总览

---

本项目用于学习与实践；仓库内不含任何真实密钥（`.env` 已在 `.gitignore` 中，仅保留 `.env.example` 占位模板）。
