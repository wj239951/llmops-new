// 与后端 Pydantic schema 对齐的前端类型定义。
// 后端序列化后日期字段是 ISO 字符串，这里统一用 string。

/** 当前登录用户信息（对应 GET /api/auth/me） */
export interface AuthUser {
  id: number | null
  email?: string | null
  phone?: string | null
  display_name: string
  masked_account: string
  role: string
  is_demo?: boolean
  created_at?: string | null
}

/** 登录/注册成功响应（对应 AuthTokenResponse） */
export interface AuthTokenResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: AuthUser
}

/** Prompt 模板（对应 PromptOut） */
export interface Prompt {
  id: number
  user_id?: number | null
  is_system?: boolean
  name: string
  description: string | null
  system_prompt: string
  model_provider: string
  model_name: string | null
  temperature: number
  top_p: number
  enabled: boolean
  created_at: string
  updated_at: string
}

/** Agent 运行列表摘要（对应 GET /api/agent/runs） */
export interface AgentRunSummary {
  run_id: string
  conversation_id: string | null
  user_query: string
  status: string
  model_provider: string
  model_name: string
  step_count: number
  span_count: number
  total_tokens: number
  latency_ms: number
  tools_used: string[]
  created_at: string
  updated_at: string
}

export interface AgentRunListResponse {
  items: AgentRunSummary[]
  total: number
  page: number
  page_size: number
}

/** 新建/修改 Prompt 的入参（对应 PromptCreate / PromptUpdate） */
export interface PromptPayload {
  name?: string
  description?: string | null
  system_prompt?: string
  model_provider?: string
  model_name?: string | null
  temperature?: number
  top_p?: number
  enabled?: boolean
}

/** 知识库文档（对应 KnowledgeOut） */
export interface KnowledgeDocument {
  id: number
  user_id?: number | null
  is_system?: boolean
  title: string
  content: string
  source: string | null
  created_at: string
}

/** 知识库分页响应（对应 KnowledgePage） */
export interface KnowledgePage {
  items: KnowledgeDocument[]
  total: number
  page: number
  page_size: number
}

/** 新建/修改知识库文档的入参（对应 KnowledgeCreate / KnowledgeUpdate） */
export interface KnowledgePayload {
  title?: string
  content?: string
  source?: string | null
}


/** 图片识别结果（后端 OCR 提取，未启用/无图时为 null） */
export interface ImageInfo {
  /** 识别引擎，目前固定 rapidocr */
  engine: string
  /** 提取到的字符数 */
  chars: number
  /** 识别耗时（ms） */
  ms: number
  /** 是否因超长被截断 */
  truncated: boolean
  /** 识别到的文本（最多返回前 500 字） */
  text: string
}

/** 聊天请求（对应 ChatRequest） */
export interface ChatRequestPayload {
  query: string
  prompt_id?: number | null
  system_prompt?: string | null
  model_provider?: string | null
  model_name?: string | null
  temperature?: number
  top_p?: number
  use_rag?: boolean
  /** 精排开关：null/省略=跟随服务端配置，true/false=本次请求强制开/关 */
  use_rerank?: boolean | null
  /** 输入清洗开关：null/省略=跟随服务端配置，true/false=本次请求强制开/关 */
  use_clean?: boolean | null
  /** 精细清洗：true=本次请求把清洗升级到模型通道（服务端不允许时自动退回规则） */
  use_clean_model?: boolean | null
  /** 用户随本轮消息发的图片（data URI 或裸 base64），服务端 OCR 后与 query 合并检索 */
  image_base64?: string | null
  conversation_id?: string | null
  memory_enabled?: boolean
}

/** 输入清洗结果（对应后端 InputCleaner.preprocess 的元信息） */
export interface CleanInfo {
  /** off / rule / model */
  mode: string
  applied: boolean
  changed: boolean
  /** 模型通道失败时的兜底通道：rule / off */
  fallback?: string | null
  /** 为什么回退：error=模型通道失败；not_allowed=服务端未允许请求级模型通道 */
  fallback_reason?: string | null
  /** off / empty / too_long / error / already_clean / empty_after_clean */
  reason?: string | null
  ms?: number
  /** 本次请求是否申请了模型通道（前端用它区分「我点了」与「服务端真跑了」） */
  requested_model?: boolean
  /** 清洗后的文本（仅当内容真的变了才下发，最多 200 字） */
  clean_query?: string
}

/** 引用来源（RAG 命中片段） */
export interface Source {
  title: string
  snippet: string
  source: string | null
  score?: number
}

/** 聊天返回（对应 ChatResponse） */
export interface ChatResponse {
  answer: string
  reasoning: string | null
  thought: string
  model_provider: string
  model_name: string
  total_tokens: number
  latency_ms: number
  conversation_id: string | null
  rag_status: RagStatus
  sources: Source[]
  /** 本次实际生效的打分方式：off / cosine / rerank */
  score_mode?: string | null
  /** 用户是否请求了精排 */
  rerank_requested?: boolean | null
  /** 服务端精排是否真的可用（false 时已回退余弦） */
  rerank_available?: boolean | null
  /** 输入清洗结果（未启用/未改动时 applied=false） */
  clean?: CleanInfo | null
  /** 图片识别结果（未启用/无图时为 null） */
  image?: ImageInfo | null
  /** 阶段耗时（ms），用于展示“时间花在哪” */
  timings?: PhaseTimings | null
}

/** RAG 判定：off=未启用，no_hit=启用但无过阈值片段，
 *  weak_hit=top1 仅勉强过阈值（不可当可靠依据），hit=正常命中，
 *  error=向量检索失败（不是无命中） */
export type RagStatus = 'off' | 'no_hit' | 'weak_hit' | 'hit' | 'error'

/** SSE 流式聊天的 meta 事件（event: meta），连接建立后先行下发 */
export interface ChatStreamMeta {
  conversation_id: string | null
  model_provider: string
  model_name: string
  prompt_name: string | null
  rag_status: RagStatus
  sources: Source[]
  score_mode?: string | null
  rerank_requested?: boolean | null
  rerank_available?: boolean | null
  clean?: CleanInfo | null
  image?: ImageInfo | null
}

/** SSE 流式聊天的 done 事件（event: done），流结束时一次性给出最终值 */
export interface ChatStreamDone {
  answer: string
  reasoning: string | null
  thought: string
  model_provider: string
  model_name: string
  total_tokens: number
  latency_ms: number
  first_token_ms: number
  conversation_id: string | null
  prompt_name: string | null
  rag_status: RagStatus
  sources: Source[]
  score_mode?: string | null
  rerank_requested?: boolean | null
  rerank_available?: boolean | null
  clean?: CleanInfo | null
  image?: ImageInfo | null
  timings?: PhaseTimings | null
}

/** 聊天页可选项（对应 GET /api/chat/options） */
export interface ChatOptions {
  rerank_enabled: boolean
  rerank_model: string
  hybrid_enabled: boolean
  score_threshold_cosine: number
  score_threshold_rerank: number
  /** 输入清洗模式：off / rule / model */
  clean_mode: string
  /** 服务端是否默认开启清洗 */
  clean_enabled: boolean
  /** 模型通道失败时的兜底通道 */
  clean_fallback: string
  /** 服务端是否允许请求级「精细清洗」（false 时按钮隐藏） */
  clean_model_allowed?: boolean
  /** 服务端是否启用多步工具 Agent */
  agent_enabled?: boolean
}

/** 会话（对应 Conversation） */
export interface Conversation {
  id: string
  title: string
  created_at: string
  updated_at: string
}

/** Agent 运行列表摘要（对应 GET /api/agent/runs） */
export interface AgentRunSummary {
  run_id: string
  conversation_id: string | null
  user_query: string
  status: string
  model_provider: string
  model_name: string
  step_count: number
  span_count: number
  total_tokens: number
  latency_ms: number
  tools_used: string[]
  created_at: string
  updated_at: string
}

export interface AgentRunListResponse {
  items: AgentRunSummary[]
  total: number
  page: number
  page_size: number
}

/** 会话内的一条消息（getMessages 返回项） */
export interface ChatMessage {
  user_input: string
  assistant_output: string
  model_provider: string
  model_name: string
  created_at: string
}

/** 阶段耗时（毫秒）。老数据没有这一列，所以字段都可选 */
export interface PhaseTimings {
  prepare_ms?: number
  retrieve_ms?: number
  rerank_ms?: number
  llm_ms?: number
  first_token_ms?: number | null
  total_ms?: number
}

/** 运行日志条目（logs 接口返回项） */
export interface ChatLog {
  id: number
  user_input: string
  assistant_output: string
  model_provider: string
  model_name: string
  prompt_name: string | null
  total_tokens: number
  latency_ms: number
  timings?: PhaseTimings | null
  status: string
  error_message: string | null
  created_at: string
}

/** 运行日志分页返回 */
export interface LogListResponse {
  items: ChatLog[]
  total: number
  page: number
  page_size: number
}

/** 运行日志查询参数 */
export interface LogQueryParams {
  page?: number
  page_size?: number
  status?: string
}

/** Agent 工具定义（对应 GET /api/agent/tools） */
export interface AgentToolInfo {
  name: string
  description: string
  category: string
  requires_approval: boolean
  source?: string
  parameters: Record<string, unknown>
}

/** Agent 单步执行记录 */
export interface AgentStepItem {
  step: number
  tool_name: string
  arguments: Record<string, unknown>
  status: string
  latency_ms: number
  result_preview: string
  error?: string | null
}

/** 待人工审批的高危工具调用 */
export interface AgentPendingApproval {
  run_id: string
  step: number
  tool_call_id: string
  tool_name: string
  arguments: Record<string, unknown>
  reason: string
}

/** Agent 运行请求 */
export interface AgentRunPayload {
  query: string
  conversation_id?: string | null
  memory_enabled?: boolean
  model_provider?: string | null
  model_name?: string | null
  temperature?: number
  top_p?: number
  use_rerank?: boolean | null
  use_clean?: boolean | null
  image_base64?: string | null
  max_steps?: number | null
  require_approval?: boolean
}

/** Agent 运行响应（同步 / 流式 done 汇总） */
export interface AgentRunResponse {
  run_id: string
  status: 'completed' | 'awaiting_approval' | 'rejected' | 'failed'
  answer: string
  reasoning: string | null
  model_provider: string
  model_name: string
  total_tokens: number
  latency_ms: number
  conversation_id: string | null
  rag_status: RagStatus
  sources: Source[]
  steps: AgentStepItem[]
  pending_approval: AgentPendingApproval | null
  clean?: CleanInfo | null
  image?: ImageInfo | null
}

export type AgentStreamDone = AgentRunResponse

/** Agent 轨迹 Span（对应 GET /api/agent/runs/:runId/traces） */
export interface AgentTraceSpan {
  id: number
  run_id: string
  conversation_id: string | null
  step_index: number
  span_type: string
  name: string
  input_json: Record<string, unknown> | null
  output_json: Record<string, unknown> | null
  status: string
  latency_ms: number
  tokens: number
  created_at: string
}

/** 工业设备检修工单 */
export interface WorkOrderItem {
  id: number
  order_no: string
  equipment_code: string
  fault_code: string | null
  title: string
  description: string
  priority: string
  status: string
  requested_by: string
  approved_by: string | null
  created_at: string
  updated_at: string
}

/** Agent 运行列表摘要（对应 GET /api/agent/runs） */
export interface AgentRunSummary {
  run_id: string
  conversation_id: string | null
  user_query: string
  status: string
  model_provider: string
  model_name: string
  step_count: number
  span_count: number
  total_tokens: number
  latency_ms: number
  tools_used: string[]
  created_at: string
  updated_at: string
}

export interface AgentRunListResponse {
  items: AgentRunSummary[]
  total: number
  page: number
  page_size: number
}
