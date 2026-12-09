import type {
  AgentPendingApproval,
  AgentStepItem,
  CleanInfo,
  ImageInfo,
  PhaseTimings,
  RagStatus,
  Source,
} from '../types'

/** Nova 对话里的一条消息；助手消息同时携带整条链路的观测数据，供右侧洞察面板可视化 */
export interface NovaMsg {
  id: number
  role: 'user' | 'assistant'
  /** 已显示的文本（打字机平滑后） */
  content: string
  /** 已收到的完整文本（流式累加 / done 覆盖） */
  target: string
  reasoning: string
  reasoningOpen: boolean
  /** 用户消息附带的图片预览 */
  image?: string
  /** chat=普通对话，agent=多步工具，history=历史回放（无链路数据） */
  mode: 'chat' | 'agent' | 'history'
  streaming: boolean
  /** preparing / retrieving / generating / done / error / cancelled / awaiting / 其它 agent phase */
  phase: string
  flags: { rag: boolean; rerank: boolean; clean: boolean }
  model: string
  promptName: string | null
  ragStatus: RagStatus
  sources: Source[]
  scoreMode: string
  rerankRequested: boolean
  rerankAvailable: boolean | null
  clean: CleanInfo | null
  imageInfo: ImageInfo | null
  timings: PhaseTimings | null
  tokens: number
  latency: number
  /** 客户端测得的首字延迟 */
  ttft: number | null
  serverTtft: number | null
  startedAt: number
  firstAt: number
  endedAt: number
  /** 已接收的输出字符数（含思考） */
  charsOut: number
  /** 输出速度采样（字/秒），用于实时火花线 */
  speed: number[]
  steps: AgentStepItem[]
  agentStep: { step: number; max: number; phase: string } | null
  runId: string
  pending: AgentPendingApproval | null
  approvalArgs: string
  approvalComment: string
  approving: boolean
  error: string
  thought: string
  createdAt: string
}

let seq = 1
export function newMsg(partial: Partial<NovaMsg>): NovaMsg {
  return {
    id: seq++,
    role: 'assistant',
    content: '',
    target: '',
    reasoning: '',
    reasoningOpen: true,
    mode: 'chat',
    streaming: false,
    phase: 'idle',
    flags: { rag: false, rerank: false, clean: false },
    model: '',
    promptName: null,
    ragStatus: 'off',
    sources: [],
    scoreMode: '',
    rerankRequested: false,
    rerankAvailable: null,
    clean: null,
    imageInfo: null,
    timings: null,
    tokens: 0,
    latency: 0,
    ttft: null,
    serverTtft: null,
    startedAt: 0,
    firstAt: 0,
    endedAt: 0,
    charsOut: 0,
    speed: [],
    steps: [],
    agentStep: null,
    runId: '',
    pending: null,
    approvalArgs: '',
    approvalComment: '',
    approving: false,
    error: '',
    thought: '',
    createdAt: new Date().toISOString(),
    ...partial,
  }
}

export function fmtMs(ms?: number | null): string {
  if (ms == null || ms <= 0) return '—'
  return ms >= 1000 ? `${(ms / 1000).toFixed(ms >= 10000 ? 1 : 2)}s` : `${Math.round(ms)}ms`
}
