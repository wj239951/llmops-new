// Agent API 封装：工具列表、同步/流式运行、HITL 审批恢复、轨迹与工单查询
import { http } from './request'
import type {
  AgentPendingApproval,
  AgentRunListResponse,
  AgentRunPayload,
  AgentRunResponse,
  AgentStreamDone,
  AgentToolInfo,
  AgentTraceSpan,
  WorkOrderItem,
} from '../types'

export function listAgentTools() {
  return http.get<AgentToolInfo[]>('/agent/tools')
}

export function runAgent(data: AgentRunPayload, signal?: AbortSignal) {
  return http.post<AgentRunResponse>('/agent/run', data, { signal })
}

export function approveAgentRun(
  runId: string,
  body: { approved: boolean; modified_args?: Record<string, unknown>; comment?: string },
  signal?: AbortSignal,
) {
  return http.post<AgentRunResponse>(`/agent/runs/${runId}/approve`, body, { signal })
}

export function listAgentRuns(params?: { page?: number; page_size?: number; status?: string }) {
  return http.get<AgentRunListResponse>('/agent/runs', { params })
}

export function getAgentTraces(runId: string) {
  return http.get<AgentTraceSpan[]>(`/agent/runs/${runId}/traces`)
}

export function listWorkOrders(equipmentCode?: string) {
  return http.get<WorkOrderItem[]>('/agent/work-orders', {
    params: equipmentCode ? { equipment_code: equipmentCode } : undefined,
  })
}

export function updateWorkOrderStatus(
  orderNo: string,
  status: 'open' | 'in_progress' | 'completed' | 'cancelled',
) {
  return http.patch<WorkOrderItem>(`/agent/work-orders/${orderNo}`, { status })
}

export interface AgentStreamHandlers {
  onStatus?: (phase: string) => void
  onMeta?: (meta: {
    run_id?: string
    conversation_id?: string | null
    model_provider?: string
    model_name?: string
  }) => void
  onStep?: (stepInfo: { step: number; phase: string; max_steps: number }) => void
  onToolCall?: (ev: {
    step: number
    tool_call_id: string
    name: string
    arguments: unknown
  }) => void
  onToolResult?: (ev: {
    step: number
    tool_call_id: string
    name: string
    status: string
    latency_ms: number
    result: Record<string, unknown>
  }) => void
  onApprovalRequired?: (pending: AgentPendingApproval) => void
  onReasoning?: (delta: string) => void
  onDelta?: (content: string) => void
  onDone?: (done: AgentStreamDone) => void
  onError?: (message: string) => void
}

function parseSseFrame(rawFrame: string): { event: string; data: unknown } | null {
  let event = ''
  const dataLines: string[] = []
  for (const line of rawFrame.split('\n')) {
    if (line.startsWith('event:')) {
      event = line.slice('event:'.length).trim()
    } else if (line.startsWith('data:')) {
      let value = line.slice('data:'.length)
      if (value.startsWith(' ')) value = value.slice(1)
      dataLines.push(value)
    }
  }
  if (!event && dataLines.length === 0) return null
  const dataText = dataLines.join('\n')
  if (dataText === '') return { event, data: null }
  try {
    return { event, data: JSON.parse(dataText) as unknown }
  } catch {
    return { event, data: dataText }
  }
}

async function consumeAgentSse(
  url: string,
  body: unknown,
  handlers: AgentStreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const token = localStorage.getItem('token')
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'text/event-stream',
  }
  if (token) headers.Authorization = `Bearer ${token}`

  const baseURL = import.meta.env.VITE_API_BASE_URL as string
  const resp = await fetch(`${baseURL}${url}`, {
    method: 'POST',
    headers,
    body: JSON.stringify(body),
    signal,
  })

  if (resp.status === 401) {
    localStorage.removeItem('token')
    localStorage.removeItem('auth_user')
    location.reload()
    throw new Error('登录已过期，请重新登录')
  }
  if (!resp.ok) {
    throw new Error(`Agent 流式请求失败：HTTP ${resp.status}`)
  }
  if (!resp.body) {
    throw new Error('Agent 流式请求失败：响应体为空')
  }

  const reader = resp.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  const dispatchFrames = (flush: boolean) => {
    buffer = buffer.replace(/\r\n/g, '\n')
    const frames = buffer.split('\n\n')
    buffer = flush ? '' : (frames.pop() ?? '')
    for (const frame of frames) {
      const parsed = parseSseFrame(frame)
      if (!parsed) continue
      const data = (parsed.data ?? {}) as Record<string, unknown>
      switch (parsed.event) {
        case 'status':
          if (typeof data.phase === 'string') handlers.onStatus?.(data.phase)
          break
        case 'meta':
          handlers.onMeta?.(data as { run_id?: string; conversation_id?: string | null; model_provider?: string; model_name?: string })
          break
        case 'step':
          handlers.onStep?.(data as { step: number; phase: string; max_steps: number })
          break
        case 'tool_call':
          handlers.onToolCall?.(data as { step: number; tool_call_id: string; name: string; arguments: unknown })
          break
        case 'tool_result':
          handlers.onToolResult?.(data as { step: number; tool_call_id: string; name: string; status: string; latency_ms: number; result: Record<string, unknown> })
          break
        case 'approval_required':
          handlers.onApprovalRequired?.(parsed.data as AgentPendingApproval)
          break
        case 'reasoning':
          if (typeof data.delta === 'string') handlers.onReasoning?.(data.delta)
          break
        case 'delta':
          if (typeof data.content === 'string') handlers.onDelta?.(data.content)
          break
        case 'done':
          handlers.onDone?.(parsed.data as AgentStreamDone)
          break
        case 'error':
          handlers.onError?.(typeof data.message === 'string' ? data.message : 'Agent 运行失败')
          break
        default:
          break
      }
    }
  }

  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      dispatchFrames(false)
    }
    buffer += decoder.decode()
    dispatchFrames(true)
  } finally {
    reader.releaseLock()
  }
}

export function runAgentStream(
  payload: AgentRunPayload,
  handlers: AgentStreamHandlers,
  signal?: AbortSignal,
) {
  return consumeAgentSse('/agent/stream', payload, handlers, signal)
}

export function approveAgentRunStream(
  runId: string,
  body: { approved: boolean; modified_args?: Record<string, unknown>; comment?: string },
  handlers: AgentStreamHandlers,
  signal?: AbortSignal,
) {
  return consumeAgentSse(`/agent/runs/${runId}/approve/stream`, body, handlers, signal)
}
