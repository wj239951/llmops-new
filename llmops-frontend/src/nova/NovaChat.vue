<template>
  <div class="nc">
    <!-- ===== 左：会话列表 ===== -->
    <div class="nc-side">
      <button class="nc-new" :disabled="busy" @click="newChat">
        <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M12 5v14M5 12h14" /></svg>
        新建对话
      </button>
      <div class="nc-search">
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
        <input v-model="convSearch" placeholder="搜索会话" />
      </div>
      <div class="nc-side-label">历史会话 <span>{{ conversations.length }}</span></div>
      <div class="nc-conv-list">
        <div
          v-for="c in filteredConvs"
          :key="c.id"
          class="nc-conv"
          :class="{ active: c.id === conversationId }"
          @click="openConversation(c)"
        >
          <span class="nc-conv-dot" />
          <div class="nc-conv-main">
            <div class="nc-conv-title">{{ c.title || '未命名会话' }}</div>
            <div class="nc-conv-time">{{ relTime(c.updated_at || c.created_at) }}</div>
          </div>
          <button class="nc-conv-del" title="删除会话" @click.stop="removeConversation(c)">
            <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" /></svg>
          </button>
        </div>
        <div v-if="!filteredConvs.length" class="nc-empty-mini">暂无会话</div>
      </div>
      <div class="nc-side-foot">
        <div><b>{{ sessionStats.turns }}</b><span>本会话轮次</span></div>
        <div><b>{{ sessionStats.tokens }}</b><span>累计 Tokens</span></div>
        <div><b>{{ sessionStats.avg }}</b><span>平均耗时</span></div>
      </div>
    </div>

    <!-- ===== 中：对话区 ===== -->
    <div class="nc-main">
      <div class="nc-head">
        <div class="nc-head-title">
          <span class="nc-head-pulse" :class="{ live: busy }" />
          {{ currentTitle }}
        </div>
        <div class="nc-chips">
          <span class="nc-chip model" @click="showSettings = true">
            {{ form.model_provider === 'ollama' ? 'Ollama' : 'DeepSeek' }} · {{ form.model_name }}
          </span>
          <button class="nc-chip tg" :class="{ on: form.use_agent }" title="多步工具 Agent" @click="form.use_agent = !form.use_agent">
            <i />Agent
          </button>
          <button class="nc-chip tg" :class="{ on: form.use_rag || form.use_agent }" :disabled="form.use_agent" title="知识库检索增强" @click="form.use_rag = !form.use_rag">
            <i />RAG
          </button>
          <button class="nc-chip tg" :class="{ on: form.use_rerank && (form.use_rag || form.use_agent) }" :disabled="!form.use_rag && !form.use_agent" title="Cross-encoder 精排" @click="form.use_rerank = !form.use_rerank">
            <i />精排
          </button>
          <button class="nc-chip tg" :class="{ on: form.use_clean }" title="输入清洗" @click="form.use_clean = !form.use_clean">
            <i />清洗
          </button>
          <button class="nc-chip tg" :class="{ on: form.memory_enabled }" title="多轮记忆" @click="form.memory_enabled = !form.memory_enabled">
            <i />记忆
          </button>
          <button class="nc-chip gear" :class="{ on: showSettings }" @click="showSettings = !showSettings">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" /></svg>
            设置
          </button>
        </div>

        <!-- 设置面板 -->
        <template v-if="showSettings">
          <div class="nc-mask" @click="showSettings = false" />
          <div class="nc-settings">
            <div class="nc-set-title">模型与链路设置</div>
            <div class="nc-set-row">
              <label>模型提供商</label>
              <div class="nc-seg">
                <button :class="{ on: form.model_provider === 'deepseek' }" @click="form.model_provider = 'deepseek'">DeepSeek 云端</button>
                <button :class="{ on: form.model_provider === 'ollama' }" @click="form.model_provider = 'ollama'">本地 Ollama</button>
              </div>
            </div>
            <div class="nc-set-row">
              <label>模型名称</label>
              <el-select v-model="form.model_name" size="small" style="width: 100%">
                <el-option v-for="mo in modelOptions" :key="mo" :label="mo" :value="mo" />
              </el-select>
            </div>
            <div class="nc-set-row">
              <label>Prompt 模板</label>
              <el-select v-model="form.prompt_id" size="small" clearable placeholder="默认（不指定）" style="width: 100%" :disabled="form.use_agent">
                <el-option v-for="p in prompts" :key="p.id" :label="p.name" :value="p.id" />
              </el-select>
            </div>
            <div class="nc-set-grid">
              <div class="nc-set-sw"><span>Agent 模式<em>多步工具编排</em></span><el-switch v-model="form.use_agent" /></div>
              <div class="nc-set-sw"><span>RAG 检索<em>知识库增强</em></span><el-switch v-model="form.use_rag" :disabled="form.use_agent" /></div>
              <div class="nc-set-sw"><span>精排<em>{{ opts.rerankEnabled ? opts.rerankModel || '可用' : '不可用·回退余弦' }}</em></span><el-switch v-model="form.use_rerank" :disabled="!form.use_rag && !form.use_agent" /></div>
              <div class="nc-set-sw"><span>输入清洗<em>{{ cleanModeText }}</em></span><el-switch v-model="form.use_clean" /></div>
              <div v-if="showModelCleanSwitch" class="nc-set-sw"><span>精细清洗<em>模型通道 · 失败回退规则</em></span><el-switch v-model="form.use_clean_model" :disabled="!form.use_clean" /></div>
              <div class="nc-set-sw"><span>会话记忆<em>携带历史上下文</em></span><el-switch v-model="form.memory_enabled" /></div>
            </div>
            <div v-if="form.use_agent && agentTools.length" class="nc-set-row">
              <label>可用工具（{{ agentTools.length }}）</label>
              <div class="nc-tools">
                <span v-for="t in agentTools" :key="t.name" class="nc-tool" :class="{ warn: t.requires_approval }" :title="t.description">
                  {{ t.name }}<b v-if="t.requires_approval">审批</b>
                </span>
              </div>
            </div>
          </div>
        </template>
      </div>

      <div class="nc-flowbar" :class="{ on: busy }" />

      <div ref="scroller" class="nc-msgs" @scroll="onScroll" @click="onMsgAreaClick">
        <!-- 空状态 -->
        <div v-if="!msgs.length" class="nc-hero">
          <div class="nc-orb">
            <div class="nc-orb-ring r1" />
            <div class="nc-orb-ring r2" />
            <div class="nc-orb-core" />
          </div>
          <h2>有什么设备问题需要我分析？</h2>
          <p>知识库检索 · 多步工具 Agent · 全链路实时可观测</p>
          <div class="nc-suggest">
            <div v-for="s in suggestions" :key="s.q" class="nc-sg" @click="useSuggestion(s)">
              <span class="nc-sg-tag" :class="s.agent ? 'agent' : 'rag'">{{ s.agent ? 'Agent' : 'RAG' }}</span>
              <div class="nc-sg-q">{{ s.q }}</div>
              <div class="nc-sg-d">{{ s.d }}</div>
            </div>
          </div>
        </div>

        <template v-for="m in msgs" :key="m.id">
          <div v-if="m.role === 'user'" class="nc-row user">
            <div class="nc-bubble">
              <img v-if="m.image" :src="m.image" class="nc-uimg" alt="附图" />
              <div>{{ m.content }}</div>
            </div>
          </div>

          <div v-else class="nc-row ai" :class="{ selected: selected?.id === m.id }" @click="selectedId = m.id">
            <div class="nc-avatar" :class="{ live: m.streaming }">
              <svg viewBox="0 0 32 32" width="18" height="18"><polygon points="16,3 28,10 28,22 16,29 4,22 4,10" fill="none" stroke="currentColor" stroke-width="2.2" /><circle cx="16" cy="16" r="4" fill="currentColor" /></svg>
            </div>
            <div class="nc-ai">
              <div class="nc-ai-meta">
                <span class="nc-mode" :class="m.mode">{{ m.mode === 'agent' ? 'AGENT' : m.mode === 'history' ? 'HISTORY' : m.flags.rag ? 'RAG' : 'CHAT' }}</span>
                <span>{{ m.model }}</span>
                <span v-if="m.streaming" class="nc-live-text">{{ phaseText(m) }}</span>
              </div>

              <!-- Agent 工具调用（内联小轨迹） -->
              <div v-if="m.steps.length" class="nc-inline-steps">
                <span v-for="(st, k) in m.steps" :key="k" class="nc-istep" :class="stepClass(st.status)">
                  <i />{{ st.tool_name }}<em v-if="st.latency_ms">{{ fmtMs(st.latency_ms) }}</em>
                </span>
              </div>

              <!-- 思考过程 -->
              <div v-if="m.reasoning" class="nc-think" :class="{ open: m.reasoningOpen, live: m.streaming && !m.target }">
                <div class="nc-think-head" @click.stop="m.reasoningOpen = !m.reasoningOpen">
                  <span class="nc-think-ico" />
                  {{ m.streaming && !m.target ? '深度思考中' : '思考过程' }}
                  <span class="nc-think-len">{{ m.reasoning.length }} 字</span>
                  <svg class="nc-caret" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 9l6 6 6-6" /></svg>
                </div>
                <div v-show="m.reasoningOpen" class="nc-think-body">{{ m.reasoning }}</div>
              </div>

              <!-- 等待首包骨架 -->
              <div v-if="m.streaming && !m.content && !m.reasoning && !m.pending" class="nc-wait">
                <div class="nc-wait-text">{{ phaseText(m) }}<span class="nc-dots"><i /><i /><i /></span></div>
                <div class="nc-shimmer" style="width: 92%" />
                <div class="nc-shimmer" style="width: 76%" />
                <div class="nc-shimmer" style="width: 58%" />
              </div>

              <div
                v-if="m.content"
                class="nc-md"
                :class="{ typing: m.streaming || m.content !== m.target }"
                v-html="renderMarkdown(m.content)"
              />

              <div v-if="m.error" class="nc-err">⚠ {{ m.error }}</div>
              <div v-if="m.phase === 'cancelled'" class="nc-cancel">■ 已停止生成</div>

              <!-- Human-in-the-loop 审批 -->
              <div v-if="m.pending" class="nc-approval" @click.stop>
                <div class="nc-ap-head">
                  <span class="nc-ap-ico">!</span>
                  <div>
                    <div class="nc-ap-title">高危操作待审批 · {{ m.pending.tool_name }}</div>
                    <div class="nc-ap-reason">{{ m.pending.reason }}</div>
                  </div>
                </div>
                <label>执行参数（可修改 JSON）</label>
                <textarea v-model="m.approvalArgs" rows="6" spellcheck="false" />
                <input v-model="m.approvalComment" placeholder="审批备注（可选）" />
                <div class="nc-ap-btns">
                  <button class="ok" :disabled="m.approving" @click="handleApproval(m, true)">✓ 批准执行</button>
                  <button class="no" :disabled="m.approving" @click="handleApproval(m, false)">✕ 拒绝</button>
                </div>
              </div>

              <div v-if="!m.streaming && m.mode !== 'history' && (m.content || m.error)" class="nc-foot">
                <span class="nc-rag" :class="m.ragStatus">{{ ragLabel(m.ragStatus) }}</span>
                <span v-if="m.sources.length">◎ {{ m.sources.length }} 个来源</span>
                <span>⚡ {{ fmtMs(m.latency || m.endedAt - m.startedAt) }}</span>
                <span v-if="m.tokens">◈ {{ m.tokens }} tokens</span>
                <span v-if="m.ttft">首字 {{ fmtMs(m.serverTtft || m.ttft) }}</span>
                <span class="nc-foot-sp" />
                <button @click.stop="copyText(m.target)">复制</button>
                <button :disabled="busy" @click.stop="regenerate(m)">重新生成</button>
              </div>
              <div v-else-if="m.mode === 'history' && !m.streaming" class="nc-foot hist">
                <span>{{ m.createdAt.replace('T', ' ').slice(0, 16) }}</span>
                <span class="nc-foot-sp" />
                <button @click.stop="copyText(m.target)">复制</button>
              </div>
            </div>
          </div>
        </template>
        <div style="height: 12px" />
      </div>

      <button v-if="!autoScroll && msgs.length" class="nc-tobottom" @click="scrollBottom(true)">
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.4"><path d="M12 5v14M6 13l6 6 6-6" /></svg>
      </button>

      <!-- 输入区 -->
      <div class="nc-composer-wrap">
        <div class="nc-composer" :class="{ busy }">
          <div v-if="imageBase64" class="nc-attach">
            <img :src="imageBase64" alt="" />
            <span>{{ imageName }}</span>
            <button @click="clearImage">×</button>
          </div>
          <textarea
            ref="ta"
            v-model="input"
            rows="1"
            :placeholder="form.use_agent ? '描述一个运维任务，Agent 会自动规划并调用工具…' : '输入问题，例如：注塑机报警 E-021 如何处理？'"
            @keydown="onKey"
            @input="autosize"
          />
          <div class="nc-cbar">
            <button class="nc-icon" title="附加图片（OCR 识别后参与检索）" @click="fileInput?.click()">
              <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2"><path d="M21.4 11.1l-9.2 9.2a6 6 0 0 1-8.5-8.5l9.2-9.2a4 4 0 0 1 5.7 5.7l-9.2 9.2a2 2 0 0 1-2.8-2.8l8.5-8.5" /></svg>
            </button>
            <input ref="fileInput" type="file" accept="image/*" hidden @change="onPickImage" />
            <span class="nc-hint">Enter 发送 · Shift + Enter 换行</span>
            <span class="nc-sp" />
            <span class="nc-count">{{ input.length }}</span>
            <button v-if="!busy" class="nc-send" :disabled="!input.trim() && !imageBase64" @click="submit()">
              发送
              <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M22 2L11 13M22 2l-7 20-4-9-9-4z" /></svg>
            </button>
            <button v-else class="nc-stop" @click="stop">
              <span class="nc-stop-sq" /> 停止
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- ===== 右：实时洞察 ===== -->
    <InsightPanel
      :msg="selected"
      :thr-cosine="opts.thrCosine"
      :thr-rerank="opts.thrRerank"
      :highlight="highlightSource"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import type {
  AgentRunPayload,
  AgentToolInfo,
  ChatRequestPayload,
  CleanInfo,
  Conversation,
  ImageInfo,
  Prompt,
  RagStatus,
  Source,
} from '../types'
import { getChatOptions, sendChat, sendChatStream } from '../api/chat'
import { approveAgentRunStream, listAgentTools, runAgent, runAgentStream } from '../api/agent'
import { listPrompts } from '../api/prompt'
import { createConversation, deleteConversation, getMessages, listConversations } from '../api/conversations'
import { renderMarkdown } from './markdown'
import { fmtMs, newMsg, type NovaMsg } from './novaTypes'
import InsightPanel from './InsightPanel.vue'

// ---------------- 状态 ----------------
const opts = reactive({
  rerankEnabled: false,
  rerankModel: '',
  cleanMode: 'off',
  cleanModelAllowed: false,
  thrCosine: 0,
  thrRerank: 0,
})
const form = reactive({
  model_provider: 'deepseek',
  model_name: 'deepseek-chat',
  prompt_id: undefined as number | undefined,
  use_agent: false,
  use_rag: true,
  use_rerank: false,
  use_clean: false,
  use_clean_model: false,
  memory_enabled: true,
})
const prompts = ref<Prompt[]>([])
const agentTools = ref<AgentToolInfo[]>([])
const conversations = ref<Conversation[]>([])
const conversationId = ref('')
const convSearch = ref('')
const msgs = ref<NovaMsg[]>([])
const selectedId = ref<number | null>(null)
const highlightSource = ref<{ msgId: number; index: number; tick: number } | null>(null)
const input = ref('')
const imageBase64 = ref('')
const imageName = ref('')
const busy = ref(false)
const showSettings = ref(false)
const autoScroll = ref(true)
const scroller = ref<HTMLElement | null>(null)
const ta = ref<HTMLTextAreaElement | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
let controller: AbortController | null = null

const suggestions = [
  { q: '注塑机 ZX-1200 报警 E-021 是什么原因？应该如何处理？', d: '知识库检索 + 引用溯源', agent: false },
  { q: '螺杆空压机日常保养有哪些要点？', d: '多来源命中 · 相关度可视化', agent: false },
  { q: '查询 ZX-1200 的设备状态、保养周期和相关备件库存', d: '多步工具编排 · 轨迹可视化', agent: true },
  { q: 'ZX-1200 加热圈库存不足，请为它创建一张高优先级检修工单', d: '高危写操作 · 人工审批', agent: true },
]

const modelOptions = computed(() =>
  form.model_provider === 'ollama'
    ? ['qwen3:4b', 'qwen2.5:3b', 'qwen3:1.7b', 'deepseek-r1:7b']
    : ['deepseek-chat', 'deepseek-reasoner'],
)
watch(
  () => form.model_provider,
  (v) => {
    form.model_name = v === 'ollama' ? 'qwen3:4b' : 'deepseek-chat'
  },
)
const cleanModeText = computed(() =>
  opts.cleanMode === 'model' ? '模型通道' : opts.cleanMode === 'rule' ? '规则清洗' : '服务端未启用',
)
const showModelCleanSwitch = computed(() => opts.cleanModelAllowed && opts.cleanMode !== 'model')

const filteredConvs = computed(() => {
  const k = convSearch.value.trim().toLowerCase()
  return k ? conversations.value.filter((c) => (c.title || '').toLowerCase().includes(k)) : conversations.value
})
const currentTitle = computed(() => {
  if (!conversationId.value) return msgs.value.length ? '新对话' : '新对话 · 等待提问'
  return conversations.value.find((c) => c.id === conversationId.value)?.title || '当前会话'
})
const selected = computed<NovaMsg | null>(() => {
  const list = msgs.value
  if (selectedId.value != null) {
    const hit = list.find((m) => m.id === selectedId.value)
    if (hit) return hit
  }
  for (let i = list.length - 1; i >= 0; i--) {
    const m = list[i]
    if (m && m.role === 'assistant') return m
  }
  return null
})
const sessionStats = computed(() => {
  const ai = msgs.value.filter((m) => m.role === 'assistant')
  const live = ai.filter((m) => m.mode !== 'history' && !m.streaming && m.latency)
  const tokens = ai.reduce((s, m) => s + (m.tokens || 0), 0)
  const avg = live.length ? live.reduce((s, m) => s + m.latency, 0) / live.length : 0
  return { turns: ai.length, tokens: tokens >= 10000 ? `${(tokens / 1000).toFixed(1)}k` : tokens, avg: avg ? fmtMs(avg) : '—' }
})

// ---------------- 工具函数 ----------------
function relTime(iso: string): string {
  const t = new Date(iso).getTime()
  if (!t) return ''
  const d = (Date.now() - t) / 1000
  if (d < 60) return '刚刚'
  if (d < 3600) return `${Math.floor(d / 60)} 分钟前`
  if (d < 86400) return `${Math.floor(d / 3600)} 小时前`
  if (d < 86400 * 7) return `${Math.floor(d / 86400)} 天前`
  return iso.slice(0, 10)
}
function ragLabel(s: RagStatus): string {
  return { off: 'RAG 未启用', no_hit: '未命中知识库', weak_hit: '弱命中', hit: '知识库命中', error: '检索失败' }[s] ?? s
}
function stepClass(status: string): string {
  if (status === 'ok') return 'ok'
  if (status === 'running') return 'run'
  if (status === 'awaiting_approval') return 'wait'
  if (['error', 'validation_error', 'rejected', 'guardrail'].includes(status)) return 'bad'
  return ''
}
function phaseText(m: NovaMsg): string {
  if (m.mode === 'agent') {
    if (m.phase === 'awaiting') return '等待人工审批'
    if (m.agentStep) {
      const p = m.agentStep.phase === 'synthesizing' ? '汇总生成' : m.agentStep.phase === 'thinking' ? '规划与调用工具' : m.agentStep.phase
      return `Agent 第 ${m.agentStep.step}/${m.agentStep.max} 步 · ${p}`
    }
    if (m.phase === 'generating') return '正在生成回答'
    return 'Agent 准备上下文'
  }
  if (m.phase === 'retrieving') return '正在检索知识库'
  if (m.phase === 'generating') return m.content || m.reasoning ? '正在生成' : '等待模型首字'
  return m.flags.clean ? '正在清洗与准备输入' : '正在准备'
}
function previewJson(val: unknown): string {
  const s = JSON.stringify(val ?? {})
  return s.length <= 220 ? s : `${s.slice(0, 220)}...`
}
async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制')
  } catch {
    ElMessage.error('复制失败')
  }
}

// ---------------- 打字机平滑 ----------------
// 后端 token 以不均匀的块到达；这里用 rAF 把「已收到」平滑地追到「已显示」，
// 积压越多追得越快，保证既顺滑又不拖延。
let raf = 0
function pump() {
  raf = 0
  let more = false
  for (const m of msgs.value) {
    if (m.role !== 'assistant' || m.content === m.target) continue
    if (!m.target.startsWith(m.content)) {
      m.content = m.target
      continue
    }
    const gap = m.target.length - m.content.length
    const step = Math.max(1, Math.ceil(gap / 7))
    m.content = m.target.slice(0, m.content.length + step)
    if (m.content !== m.target) more = true
  }
  stickBottom()
  if (more) raf = requestAnimationFrame(pump)
}
function kick() {
  if (!raf) raf = requestAnimationFrame(pump)
}

// ---------------- 输出速度采样 ----------------
let sampler: number | undefined
function startSampler(m: NovaMsg) {
  stopSampler()
  let last = 0
  sampler = window.setInterval(() => {
    const now = m.charsOut
    if (m.firstAt) {
      m.speed.push(Math.round((now - last) / 0.3))
      if (m.speed.length > 90) m.speed.shift()
    }
    last = now
  }, 300)
}
function stopSampler() {
  if (sampler) window.clearInterval(sampler)
  sampler = undefined
}

// ---------------- 滚动 ----------------
function onScroll() {
  const el = scroller.value
  if (!el) return
  autoScroll.value = el.scrollHeight - el.scrollTop - el.clientHeight < 80
}
function stickBottom() {
  if (autoScroll.value) scrollBottom(false)
}
function scrollBottom(smooth = false) {
  const el = scroller.value
  if (!el) return
  el.scrollTo({ top: el.scrollHeight, behavior: smooth ? 'smooth' : 'auto' })
  if (smooth) autoScroll.value = true
}

// 消息区点击：代码块复制 / 引用角标 → 高亮右侧来源
function onMsgAreaClick(e: MouseEvent) {
  const t = e.target as HTMLElement
  if (t.classList.contains('md-copy')) {
    e.stopPropagation()
    const code = t.closest('.md-code')?.querySelector('code')?.textContent ?? ''
    copyText(code)
    return
  }
  if (t.classList.contains('md-cite')) {
    const row = t.closest('.nc-row') as HTMLElement | null
    const idx = Number(t.dataset.cite) - 1
    const m = selected.value
    if (row && m) highlightSource.value = { msgId: m.id, index: idx, tick: Date.now() }
  }
}

// ---------------- 输入 ----------------
function autosize() {
  const el = ta.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 200)}px`
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    submit()
  }
}
function onPickImage(e: Event) {
  const el = e.target as HTMLInputElement
  const file = el.files?.[0]
  el.value = ''
  if (!file) return
  if (file.size > 8 * 1024 * 1024) {
    ElMessage.error('图片不能超过 8MB')
    return
  }
  const reader = new FileReader()
  reader.onload = () => {
    imageBase64.value = String(reader.result || '')
    imageName.value = file.name
  }
  reader.readAsDataURL(file)
}
function clearImage() {
  imageBase64.value = ''
  imageName.value = ''
}
function useSuggestion(s: { q: string; agent: boolean }) {
  form.use_agent = s.agent
  if (!s.agent) form.use_rag = true
  submit(s.q)
}

// ---------------- 数据加载 ----------------
async function loadConversations() {
  try {
    conversations.value = await listConversations()
  } catch {
    /* 拦截器已提示 */
  }
}
async function loadOptions() {
  try {
    const o = await getChatOptions()
    opts.rerankEnabled = o.rerank_enabled
    opts.rerankModel = o.rerank_model
    opts.cleanMode = o.clean_mode ?? 'off'
    opts.cleanModelAllowed = o.clean_model_allowed ?? false
    opts.thrCosine = o.score_threshold_cosine
    opts.thrRerank = o.score_threshold_rerank
    form.use_rerank = o.rerank_enabled
    form.use_clean = Boolean(o.clean_enabled)
  } catch {
    /* 可选接口失败不影响聊天 */
  }
}
async function openConversation(c: Conversation) {
  if (busy.value) {
    ElMessage.warning('正在生成中，请先停止')
    return
  }
  conversationId.value = c.id
  selectedId.value = null
  try {
    const rows = await getMessages(c.id)
    const list: NovaMsg[] = []
    for (const r of rows) {
      list.push(newMsg({ role: 'user', content: r.user_input, target: r.user_input, mode: 'history', createdAt: r.created_at }))
      list.push(
        newMsg({
          role: 'assistant',
          content: r.assistant_output,
          target: r.assistant_output,
          mode: 'history',
          phase: 'done',
          model: `${r.model_provider} / ${r.model_name}`,
          createdAt: r.created_at,
        }),
      )
    }
    msgs.value = list
  } catch {
    msgs.value = []
  }
  await nextTick()
  autoScroll.value = true
  scrollBottom()
}
function newChat() {
  conversationId.value = ''
  msgs.value = []
  selectedId.value = null
  nextTick(() => ta.value?.focus())
}
async function removeConversation(c: Conversation) {
  if (!window.confirm(`确定删除会话「${c.title || '未命名会话'}」吗？`)) return
  await deleteConversation(c.id)
  if (c.id === conversationId.value) newChat()
  await loadConversations()
}

// ---------------- 发送 ----------------
function applyInfo(
  m: NovaMsg,
  d: {
    model_provider?: string
    model_name?: string
    prompt_name?: string | null
    rag_status?: RagStatus
    sources?: Source[]
    score_mode?: string | null
    rerank_requested?: boolean | null
    rerank_available?: boolean | null
    clean?: CleanInfo | null
    image?: ImageInfo | null
  },
) {
  if (d.model_provider) m.model = `${d.model_provider} / ${d.model_name ?? ''}`
  if (d.prompt_name !== undefined) m.promptName = d.prompt_name
  if (d.rag_status) m.ragStatus = d.rag_status
  if (d.sources) m.sources = d.sources
  if (d.score_mode !== undefined) m.scoreMode = d.score_mode ?? ''
  if (d.rerank_requested !== undefined) m.rerankRequested = d.rerank_requested ?? false
  if (d.rerank_available !== undefined) m.rerankAvailable = d.rerank_available ?? null
  if (d.clean !== undefined) m.clean = d.clean ?? null
  if (d.image !== undefined) m.imageInfo = d.image ?? null
}
function markFirst(m: NovaMsg) {
  if (!m.firstAt) {
    m.firstAt = performance.now()
    m.ttft = Math.round(m.firstAt - m.startedAt)
  }
}
function pushReasoning(m: NovaMsg, d: string) {
  markFirst(m)
  m.reasoning += d
  m.charsOut += d.length
  stickBottom()
}
function pushDelta(m: NovaMsg, c: string) {
  markFirst(m)
  if (!m.target && m.reasoning) m.reasoningOpen = false
  m.target += c
  m.charsOut += c.length
  kick()
}

async function submit(preset?: string) {
  if (busy.value) return
  const q = (preset ?? input.value).trim()
  if (!q && !imageBase64.value) return
  const query = q || '请识别并解读这张图片的内容'
  const img = imageBase64.value

  // 首条消息前确保有会话，这样左侧列表能看到它，记忆也能生效
  if (!conversationId.value) {
    try {
      const conv = await createConversation()
      conversationId.value = conv.id
      conversations.value.unshift(conv)
    } catch {
      /* 创建失败则本轮按独立对话处理 */
    }
  }

  msgs.value.push(newMsg({ role: 'user', content: query, target: query, image: img || undefined }))
  msgs.value.push(
    newMsg({
      role: 'assistant',
      mode: form.use_agent ? 'agent' : 'chat',
      streaming: true,
      phase: 'preparing',
      flags: { rag: form.use_agent || form.use_rag, rerank: form.use_rerank, clean: form.use_clean },
      model: `${form.model_provider} / ${form.model_name}`,
      startedAt: performance.now(),
      reasoningOpen: true,
    }),
  )
  const m = msgs.value[msgs.value.length - 1] as NovaMsg
  selectedId.value = m.id
  input.value = ''
  clearImage()
  nextTick(autosize)
  autoScroll.value = true
  await nextTick()
  scrollBottom()

  busy.value = true
  startSampler(m)
  const ctrl = new AbortController()
  controller = ctrl
  try {
    if (form.use_agent) await runAgentFlow(m, query, img, ctrl)
    else await runChatFlow(m, query, img, ctrl)
  } finally {
    finishMsg(m)
    controller = null
    loadConversations()
  }
}

function finishMsg(m: NovaMsg) {
  busy.value = false
  stopSampler()
  m.streaming = false
  if (!m.endedAt) m.endedAt = performance.now()
  if (m.phase !== 'awaiting' && m.phase !== 'error' && m.phase !== 'cancelled') m.phase = 'done'
  kick()
}

async function runChatFlow(m: NovaMsg, query: string, img: string, ctrl: AbortController) {
  const payload: ChatRequestPayload = {
    query,
    prompt_id: form.prompt_id ?? null,
    model_provider: form.model_provider,
    model_name: form.model_name,
    use_rag: form.use_rag,
    use_rerank: form.use_rag ? form.use_rerank : null,
    use_clean: form.use_clean,
    use_clean_model: form.use_clean && form.use_clean_model,
    image_base64: img || null,
    conversation_id: conversationId.value || null,
    memory_enabled: form.memory_enabled,
  }
  let hasOut = false
  let done = false
  let bizErr = false
  try {
    try {
      await sendChatStream(
        payload,
        {
          onStatus(p) {
            m.phase = p
          },
          onMeta(meta) {
            if (meta.conversation_id) conversationId.value = meta.conversation_id
            applyInfo(m, meta)
          },
          onReasoning(d) {
            hasOut = true
            pushReasoning(m, d)
          },
          onDelta(c) {
            hasOut = true
            m.phase = 'generating'
            pushDelta(m, c)
          },
          onDone(d) {
            done = true
            m.target = d.answer || m.target
            m.reasoning = d.reasoning || m.reasoning
            m.thought = d.thought
            applyInfo(m, d)
            m.tokens = d.total_tokens
            m.latency = d.latency_ms
            m.serverTtft = d.first_token_ms || null
            m.timings = d.timings ?? null
            m.endedAt = performance.now()
            m.phase = 'done'
            kick()
          },
          onError(msg) {
            bizErr = true
            m.error = msg || '流式生成失败'
            m.phase = 'error'
          },
        },
        ctrl.signal,
      )
    } catch (err) {
      if (ctrl.signal.aborted) throw err
      if (hasOut) m.error = err instanceof Error ? err.message : '流式请求失败'
    }
    if (!done && !bizErr && !ctrl.signal.aborted) {
      if (!hasOut) {
        ElMessage.warning('流式输出不可用，已自动降级为非流式请求')
        m.phase = 'generating'
        const res = await sendChat(payload, ctrl.signal)
        m.target = res.answer
        m.reasoning = res.reasoning ?? ''
        m.thought = res.thought
        applyInfo(m, res)
        m.tokens = res.total_tokens
        m.latency = res.latency_ms
        m.timings = res.timings ?? null
        m.phase = 'done'
        kick()
      } else if (!m.error) {
        m.error = '流式输出中断，回答可能不完整'
      }
    }
  } catch {
    if (ctrl.signal.aborted) {
      m.phase = 'cancelled'
    } else if (!m.error) {
      m.error = '请求失败'
      m.phase = 'error'
    }
  }
}

function agentHandlers(m: NovaMsg, flags: { hasOut: boolean; done: boolean; bizErr: boolean }) {
  return {
    onStatus(phase: string) {
      if (m.phase !== 'awaiting') m.phase = phase
    },
    onMeta(meta: { run_id?: string; conversation_id?: string | null; model_provider?: string; model_name?: string }) {
      if (meta.run_id) m.runId = meta.run_id
      if (meta.conversation_id) conversationId.value = meta.conversation_id
      if (meta.model_provider) m.model = `${meta.model_provider} / ${meta.model_name ?? ''}`
    },
    onStep(s: { step: number; phase: string; max_steps: number }) {
      m.agentStep = { step: s.step, max: s.max_steps, phase: s.phase }
    },
    onToolCall(ev: { step: number; tool_call_id: string; name: string; arguments: unknown }) {
      flags.hasOut = true
      markFirst(m)
      m.steps.push({
        step: ev.step,
        tool_name: ev.name,
        arguments:
          typeof ev.arguments === 'object' && ev.arguments !== null
            ? (ev.arguments as Record<string, unknown>)
            : { raw: ev.arguments },
        status: 'running',
        latency_ms: 0,
        result_preview: '',
      })
    },
    onToolResult(ev: { step: number; name: string; status: string; latency_ms: number; result: Record<string, unknown> }) {
      flags.hasOut = true
      const t = [...m.steps].reverse().find((s) => s.tool_name === ev.name && s.step === ev.step)
      if (t) {
        t.status = ev.status
        t.latency_ms = ev.latency_ms
        t.result_preview = previewJson(ev.result)
      }
    },
    onApprovalRequired(p: NovaMsg['pending']) {
      if (!p) return
      flags.hasOut = true
      m.pending = p
      m.approvalArgs = JSON.stringify(p.arguments, null, 2)
      m.approvalComment = ''
      m.phase = 'awaiting'
      m.steps.push({
        step: p.step,
        tool_name: p.tool_name,
        arguments: p.arguments,
        status: 'awaiting_approval',
        latency_ms: 0,
        result_preview: '等待人工审批确认',
      })
    },
    onReasoning(d: string) {
      flags.hasOut = true
      pushReasoning(m, d)
    },
    onDelta(c: string) {
      flags.hasOut = true
      m.phase = 'generating'
      pushDelta(m, c)
    },
    onDone(d: import('../types').AgentStreamDone) {
      flags.done = true
      m.runId = d.run_id
      if (d.conversation_id) conversationId.value = d.conversation_id
      m.steps = d.steps?.length ? d.steps : m.steps
      m.sources = d.sources ?? []
      m.ragStatus = d.rag_status ?? 'off'
      applyInfo(m, { clean: d.clean, image: d.image })
      m.tokens = d.total_tokens
      m.latency = d.latency_ms
      if (d.pending_approval) {
        m.pending = d.pending_approval
        m.approvalArgs = JSON.stringify(d.pending_approval.arguments, null, 2)
        m.phase = 'awaiting'
      } else {
        m.pending = null
        m.target = d.answer || m.target
        m.reasoning = d.reasoning || m.reasoning
        m.model = `${d.model_provider} / ${d.model_name}`
        m.thought = `Agent 已完成（状态：${d.status}，共 ${d.steps?.length ?? 0} 次工具调用）`
        m.endedAt = performance.now()
        m.phase = d.status === 'failed' ? 'error' : 'done'
        if (d.status === 'failed' && !m.target) m.error = 'Agent 运行失败'
        kick()
      }
    },
    onError(msg: string) {
      flags.bizErr = true
      m.error = msg || 'Agent 运行失败'
      m.phase = 'error'
    },
  }
}

async function runAgentFlow(m: NovaMsg, query: string, img: string, ctrl: AbortController) {
  const payload: AgentRunPayload = {
    query,
    conversation_id: conversationId.value || null,
    memory_enabled: form.memory_enabled,
    model_provider: form.model_provider,
    model_name: form.model_name,
    use_rerank: form.use_rerank,
    use_clean: form.use_clean,
    image_base64: img || null,
    require_approval: true,
  }
  const flags = { hasOut: false, done: false, bizErr: false }
  try {
    try {
      await runAgentStream(payload, agentHandlers(m, flags), ctrl.signal)
    } catch (err) {
      if (ctrl.signal.aborted) throw err
      if (flags.hasOut) m.error = err instanceof Error ? err.message : 'Agent 流式请求失败'
    }
    if (!flags.done && !flags.bizErr && !flags.hasOut && !ctrl.signal.aborted) {
      const res = await runAgent(payload, ctrl.signal)
      agentHandlers(m, flags).onDone(res)
    }
  } catch {
    if (ctrl.signal.aborted) m.phase = 'cancelled'
    else if (!m.error) {
      m.error = 'Agent 请求失败'
      m.phase = 'error'
    }
  }
}

async function handleApproval(m: NovaMsg, approved: boolean) {
  if (!m.pending || busy.value) return
  let modified: Record<string, unknown> | undefined
  if (approved && m.approvalArgs.trim()) {
    try {
      modified = JSON.parse(m.approvalArgs) as Record<string, unknown>
    } catch {
      ElMessage.error('执行参数不是合法 JSON，请检查后重试')
      return
    }
  }
  const runId = m.pending.run_id
  const target = [...m.steps].reverse().find((s) => s.status === 'awaiting_approval')
  if (target) target.status = approved ? 'approved' : 'rejected'
  m.approving = true
  m.streaming = true
  m.phase = 'generating'
  m.endedAt = 0
  busy.value = true
  startSampler(m)
  const flags = { hasOut: false, done: false, bizErr: false }
  const ctrl = new AbortController()
  controller = ctrl
  try {
    await approveAgentRunStream(
      runId,
      { approved, modified_args: modified, comment: m.approvalComment || undefined },
      agentHandlers(m, flags),
      ctrl.signal,
    )
    if (!flags.done && m.pending?.run_id === runId) m.pending = null
  } catch (err) {
    if (ctrl.signal.aborted) m.phase = 'cancelled'
    else {
      m.error = err instanceof Error ? err.message : '审批恢复请求失败'
      m.phase = 'error'
    }
  } finally {
    m.approving = false
    controller = null
    finishMsg(m)
    loadConversations()
  }
}

function stop() {
  controller?.abort()
}

function regenerate(m: NovaMsg) {
  const i = msgs.value.findIndex((x) => x.id === m.id)
  for (let k = i - 1; k >= 0; k--) {
    const u = msgs.value[k]
    if (u && u.role === 'user') {
      submit(u.content)
      return
    }
  }
}

onMounted(async () => {
  loadOptions()
  loadConversations()
  try {
    prompts.value = await listPrompts()
  } catch {
    prompts.value = []
  }
  try {
    agentTools.value = await listAgentTools()
  } catch {
    agentTools.value = []
  }
})
onBeforeUnmount(() => {
  controller?.abort()
  stopSampler()
  if (raf) cancelAnimationFrame(raf)
})
</script>

<style scoped>
.nc {
  flex: 1;
  min-width: 0;
  display: grid;
  grid-template-columns: 250px minmax(0, 1fr) 380px;
  height: 100%;
}

/* ---------- 左侧 ---------- */
.nc-side {
  display: flex;
  flex-direction: column;
  border-right: 1px solid var(--nv-border);
  background: rgba(8, 13, 26, 0.6);
  padding: 14px 12px;
  min-height: 0;
}
.nc-new {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 38px;
  border-radius: 10px;
  border: 1px solid rgba(56, 189, 248, 0.4);
  background: linear-gradient(90deg, rgba(6, 182, 212, 0.2), rgba(139, 92, 246, 0.2));
  color: #e0f2fe;
  font-weight: 600;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
}
.nc-new:hover:not(:disabled) { box-shadow: 0 0 18px rgba(56, 189, 248, 0.3); transform: translateY(-1px); }
.nc-new:disabled { opacity: 0.5; cursor: not-allowed; }
.nc-search {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 12px;
  padding: 0 10px;
  height: 32px;
  border-radius: 8px;
  background: rgba(2, 6, 23, 0.6);
  border: 1px solid var(--nv-border);
  color: var(--nv-text-mute);
}
.nc-search input {
  flex: 1;
  background: transparent;
  border: none;
  outline: none;
  color: var(--nv-text);
  font-size: 12px;
}
.nc-side-label {
  margin: 16px 4px 8px;
  font-size: 11px;
  letter-spacing: 1px;
  color: var(--nv-text-mute);
  display: flex;
  justify-content: space-between;
}
.nc-conv-list { flex: 1; overflow-y: auto; margin: 0 -4px; padding: 0 4px; }
.nc-conv {
  position: relative;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 10px;
  border-radius: 9px;
  cursor: pointer;
  border: 1px solid transparent;
  transition: background 0.15s;
}
.nc-conv:hover { background: rgba(148, 163, 184, 0.07); }
.nc-conv.active {
  background: rgba(56, 189, 248, 0.09);
  border-color: rgba(56, 189, 248, 0.25);
}
.nc-conv-dot { width: 6px; height: 6px; border-radius: 50%; background: #334155; flex-shrink: 0; }
.nc-conv.active .nc-conv-dot { background: var(--nv-cyan); box-shadow: 0 0 8px var(--nv-cyan); }
.nc-conv-main { flex: 1; min-width: 0; }
.nc-conv-title { font-size: 13px; color: var(--nv-text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.nc-conv-time { font-size: 11px; color: var(--nv-text-mute); margin-top: 2px; }
.nc-conv-del {
  opacity: 0;
  border: none;
  background: transparent;
  color: var(--nv-text-mute);
  cursor: pointer;
  padding: 4px;
  border-radius: 6px;
  display: flex;
}
.nc-conv:hover .nc-conv-del { opacity: 1; }
.nc-conv-del:hover { color: var(--nv-red); background: rgba(248, 113, 113, 0.1); }
.nc-empty-mini { text-align: center; color: var(--nv-text-mute); font-size: 12px; padding: 20px 0; }
.nc-side-foot {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 6px;
  padding-top: 12px;
  border-top: 1px solid var(--nv-border);
}
.nc-side-foot div { display: flex; flex-direction: column; align-items: center; }
.nc-side-foot b { font-family: var(--nv-mono); font-size: 14px; color: var(--nv-cyan); }
.nc-side-foot span { font-size: 10px; color: var(--nv-text-mute); margin-top: 2px; }

/* ---------- 中间 ---------- */
.nc-main {
  position: relative;
  display: flex;
  flex-direction: column;
  min-height: 0;
  min-width: 0;
}
.nc-head {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 22px;
  border-bottom: 1px solid var(--nv-border);
  z-index: 20;
}
.nc-head-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  font-size: 14px;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.nc-head-pulse { width: 8px; height: 8px; border-radius: 50%; background: #334155; flex-shrink: 0; }
.nc-head-pulse.live { background: var(--nv-cyan); animation: ncPulse 1.2s infinite; }
@keyframes ncPulse {
  0% { box-shadow: 0 0 0 0 rgba(34, 211, 238, 0.7); }
  100% { box-shadow: 0 0 0 9px rgba(34, 211, 238, 0); }
}
.nc-chips { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
.nc-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 26px;
  padding: 0 10px;
  border-radius: 999px;
  font-size: 12px;
  border: 1px solid var(--nv-border);
  background: rgba(15, 23, 42, 0.6);
  color: var(--nv-text-dim);
  cursor: pointer;
  transition: all 0.2s;
  white-space: nowrap;
}
.nc-chip.model { color: #c4b5fd; border-color: rgba(167, 139, 250, 0.35); font-family: var(--nv-mono); font-size: 11px; }
.nc-chip.tg i { width: 6px; height: 6px; border-radius: 50%; background: #475569; transition: all 0.2s; }
.nc-chip.tg.on { color: #e0f2fe; border-color: rgba(34, 211, 238, 0.45); background: rgba(34, 211, 238, 0.1); }
.nc-chip.tg.on i { background: var(--nv-cyan); box-shadow: 0 0 6px var(--nv-cyan); }
.nc-chip:disabled { opacity: 0.45; cursor: not-allowed; }
.nc-chip:hover:not(:disabled) { border-color: rgba(148, 163, 184, 0.4); color: var(--nv-text); }
.nc-chip.gear.on { color: #fff; border-color: rgba(167, 139, 250, 0.6); background: rgba(139, 92, 246, 0.18); }

.nc-mask { position: fixed; inset: 0; z-index: 30; }
.nc-settings {
  position: absolute;
  top: calc(100% + 6px);
  right: 18px;
  width: 420px;
  z-index: 31;
  padding: 16px;
  border-radius: 14px;
  background: rgba(12, 19, 36, 0.97);
  border: 1px solid rgba(56, 189, 248, 0.25);
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.5), 0 0 30px rgba(56, 189, 248, 0.08);
  animation: ncDrop 0.18s ease-out;
}
@keyframes ncDrop { from { opacity: 0; transform: translateY(-6px); } }
.nc-set-title { font-weight: 700; font-size: 13px; margin-bottom: 12px; letter-spacing: 0.5px; }
.nc-set-row { margin-bottom: 12px; }
.nc-set-row label { display: block; font-size: 11px; color: var(--nv-text-mute); margin-bottom: 6px; letter-spacing: 0.5px; }
.nc-seg { display: flex; padding: 3px; border-radius: 9px; background: rgba(2, 6, 23, 0.7); border: 1px solid var(--nv-border); }
.nc-seg button {
  flex: 1;
  height: 28px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: var(--nv-text-dim);
  font-size: 12px;
  cursor: pointer;
}
.nc-seg button.on { background: var(--nv-grad); color: #fff; font-weight: 600; }
.nc-set-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 12px; }
.nc-set-sw {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  border-radius: 9px;
  background: rgba(2, 6, 23, 0.5);
  border: 1px solid var(--nv-border);
  font-size: 12px;
}
.nc-set-sw span { display: flex; flex-direction: column; }
.nc-set-sw em { font-style: normal; font-size: 10px; color: var(--nv-text-mute); margin-top: 2px; }
.nc-tools { display: flex; flex-wrap: wrap; gap: 5px; }
.nc-tool {
  font-size: 11px;
  font-family: var(--nv-mono);
  padding: 3px 8px;
  border-radius: 6px;
  background: rgba(56, 189, 248, 0.08);
  border: 1px solid rgba(56, 189, 248, 0.2);
  color: #7dd3fc;
}
.nc-tool.warn { background: rgba(251, 191, 36, 0.08); border-color: rgba(251, 191, 36, 0.3); color: #fcd34d; }
.nc-tool b { margin-left: 4px; font-size: 9px; font-weight: 600; }

.nc-flowbar { height: 2px; background: transparent; position: relative; overflow: hidden; flex-shrink: 0; }
.nc-flowbar.on::after {
  content: '';
  position: absolute;
  inset: 0;
  width: 40%;
  background: linear-gradient(90deg, transparent, #22d3ee, #a78bfa, transparent);
  animation: ncFlow 1.4s linear infinite;
}
@keyframes ncFlow { from { transform: translateX(-100%); } to { transform: translateX(250%); } }

.nc-msgs {
  flex: 1;
  overflow-y: auto;
  padding: 22px 6% 8px;
  scroll-behavior: auto;
}

/* 空状态 */
.nc-hero { display: flex; flex-direction: column; align-items: center; padding-top: 5vh; text-align: center; }
.nc-orb { position: relative; width: 110px; height: 110px; margin-bottom: 22px; }
.nc-orb-core {
  position: absolute;
  inset: 32px;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 35%, #67e8f9, #8b5cf6 70%);
  box-shadow: 0 0 40px rgba(34, 211, 238, 0.55), 0 0 80px rgba(139, 92, 246, 0.35);
  animation: ncBreath 3.2s ease-in-out infinite;
}
.nc-orb-ring { position: absolute; inset: 0; border-radius: 50%; border: 1px solid rgba(56, 189, 248, 0.35); }
.nc-orb-ring.r1 { border-style: dashed; animation: nvSpin2 14s linear infinite; }
.nc-orb-ring.r2 { inset: 14px; border-color: rgba(167, 139, 250, 0.4); border-top-color: transparent; animation: nvSpin2 5s linear infinite reverse; }
@keyframes nvSpin2 { to { transform: rotate(360deg); } }
@keyframes ncBreath { 50% { transform: scale(1.12); filter: brightness(1.2); } }
.nc-hero h2 {
  margin: 0;
  font-size: 24px;
  background: linear-gradient(90deg, #e0f2fe, #c4b5fd);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.nc-hero p { color: var(--nv-text-mute); font-size: 13px; margin: 8px 0 28px; letter-spacing: 1px; }
.nc-suggest { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; width: 100%; max-width: 720px; }
.nc-sg {
  text-align: left;
  padding: 14px 16px;
  border-radius: 12px;
  background: var(--nv-panel);
  border: 1px solid var(--nv-border);
  cursor: pointer;
  transition: all 0.2s;
}
.nc-sg:hover { border-color: var(--nv-border-hi); transform: translateY(-2px); box-shadow: 0 10px 30px rgba(34, 211, 238, 0.08); }
.nc-sg-tag { font-size: 10px; font-weight: 700; letter-spacing: 1px; padding: 2px 7px; border-radius: 5px; }
.nc-sg-tag.rag { color: #67e8f9; background: rgba(34, 211, 238, 0.12); }
.nc-sg-tag.agent { color: #c4b5fd; background: rgba(167, 139, 250, 0.14); }
.nc-sg-q { font-size: 13px; margin-top: 9px; line-height: 1.5; color: var(--nv-text); }
.nc-sg-d { font-size: 11px; margin-top: 6px; color: var(--nv-text-mute); }

/* 消息 */
.nc-row { display: flex; margin-bottom: 22px; animation: ncIn 0.3s ease-out; }
@keyframes ncIn { from { opacity: 0; transform: translateY(8px); } }
.nc-row.user { justify-content: flex-end; }
.nc-bubble {
  max-width: 72%;
  padding: 11px 15px;
  border-radius: 14px 14px 4px 14px;
  background: linear-gradient(135deg, rgba(14, 116, 144, 0.55), rgba(91, 33, 182, 0.5));
  border: 1px solid rgba(103, 232, 249, 0.22);
  font-size: 14px;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}
.nc-uimg { max-width: 220px; max-height: 160px; border-radius: 8px; display: block; margin-bottom: 8px; }
.nc-row.ai { gap: 12px; cursor: default; }
.nc-avatar {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #67e8f9;
  background: rgba(34, 211, 238, 0.08);
  border: 1px solid rgba(34, 211, 238, 0.3);
}
.nc-avatar.live { animation: ncGlow 1.6s ease-in-out infinite; }
.nc-avatar.live svg { animation: nvSpin2 3s linear infinite; }
@keyframes ncGlow { 50% { box-shadow: 0 0 16px rgba(34, 211, 238, 0.6); } }
.nc-ai {
  flex: 1;
  min-width: 0;
  padding: 12px 16px 10px;
  border-radius: 4px 14px 14px 14px;
  background: var(--nv-panel);
  border: 1px solid var(--nv-border);
  transition: border-color 0.2s, box-shadow 0.2s;
}
.nc-row.ai.selected .nc-ai { border-color: rgba(56, 189, 248, 0.35); box-shadow: 0 0 0 1px rgba(56, 189, 248, 0.08), 0 10px 30px rgba(0, 0, 0, 0.2); }
.nc-ai-meta { display: flex; align-items: center; gap: 8px; font-size: 11px; color: var(--nv-text-mute); margin-bottom: 8px; font-family: var(--nv-mono); }
.nc-mode { font-weight: 700; letter-spacing: 1px; padding: 1px 6px; border-radius: 4px; font-size: 10px; }
.nc-mode.chat { color: #67e8f9; background: rgba(34, 211, 238, 0.12); }
.nc-mode.agent { color: #c4b5fd; background: rgba(167, 139, 250, 0.15); }
.nc-mode.history { color: #94a3b8; background: rgba(148, 163, 184, 0.12); }
.nc-live-text { color: var(--nv-cyan); margin-left: auto; font-family: inherit; }

.nc-inline-steps { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
.nc-istep {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  font-family: var(--nv-mono);
  padding: 3px 9px;
  border-radius: 6px;
  background: rgba(2, 6, 23, 0.5);
  border: 1px solid var(--nv-border);
  color: var(--nv-text-dim);
}
.nc-istep i { width: 6px; height: 6px; border-radius: 50%; background: #64748b; }
.nc-istep em { font-style: normal; color: var(--nv-text-mute); }
.nc-istep.ok i { background: var(--nv-green); }
.nc-istep.run i { background: var(--nv-cyan); animation: ncPulse 1s infinite; }
.nc-istep.wait { border-color: rgba(251, 191, 36, 0.4); color: #fcd34d; }
.nc-istep.wait i { background: var(--nv-amber); }
.nc-istep.bad i { background: var(--nv-red); }

.nc-think {
  margin-bottom: 10px;
  border-radius: 10px;
  border: 1px solid rgba(167, 139, 250, 0.2);
  background: rgba(76, 29, 149, 0.1);
  overflow: hidden;
}
.nc-think-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 12px;
  font-size: 12px;
  color: #c4b5fd;
  cursor: pointer;
  user-select: none;
}
.nc-think-ico { width: 8px; height: 8px; border-radius: 2px; background: #a78bfa; transform: rotate(45deg); }
.nc-think.live .nc-think-ico { animation: nvSpin2 1.2s linear infinite; box-shadow: 0 0 8px #a78bfa; }
.nc-think-len { color: var(--nv-text-mute); font-family: var(--nv-mono); font-size: 11px; margin-left: auto; }
.nc-caret { transition: transform 0.2s; }
.nc-think.open .nc-caret { transform: rotate(180deg); }
.nc-think-body {
  padding: 2px 14px 12px 28px;
  font-size: 12.5px;
  line-height: 1.7;
  color: #a5a3c9;
  white-space: pre-wrap;
  max-height: 260px;
  overflow-y: auto;
  border-left: 2px solid rgba(167, 139, 250, 0.3);
  margin-left: 14px;
}

.nc-wait-text { font-size: 12px; color: var(--nv-cyan); margin-bottom: 10px; display: flex; align-items: center; gap: 4px; }
.nc-dots { display: inline-flex; gap: 3px; margin-left: 3px; }
.nc-dots i { width: 4px; height: 4px; border-radius: 50%; background: var(--nv-cyan); animation: ncDot 1.2s infinite; }
.nc-dots i:nth-child(2) { animation-delay: 0.15s; }
.nc-dots i:nth-child(3) { animation-delay: 0.3s; }
@keyframes ncDot { 0%, 80%, 100% { opacity: 0.2; transform: translateY(0); } 40% { opacity: 1; transform: translateY(-3px); } }
.nc-shimmer {
  height: 10px;
  border-radius: 5px;
  margin-bottom: 8px;
  background: linear-gradient(90deg, rgba(148, 163, 184, 0.06) 25%, rgba(56, 189, 248, 0.16) 50%, rgba(148, 163, 184, 0.06) 75%);
  background-size: 200% 100%;
  animation: ncShim 1.4s linear infinite;
}
@keyframes ncShim { from { background-position: 200% 0; } to { background-position: -200% 0; } }

.nc-err { margin-top: 8px; font-size: 12.5px; color: #fca5a5; padding: 8px 10px; border-radius: 8px; background: rgba(248, 113, 113, 0.08); border: 1px solid rgba(248, 113, 113, 0.25); }
.nc-cancel { margin-top: 8px; font-size: 12px; color: var(--nv-text-mute); }

.nc-approval {
  margin-top: 12px;
  padding: 14px;
  border-radius: 12px;
  border: 1px solid rgba(251, 191, 36, 0.4);
  background: linear-gradient(135deg, rgba(120, 53, 15, 0.25), rgba(15, 23, 42, 0.6));
  box-shadow: 0 0 24px rgba(251, 191, 36, 0.08);
  animation: ncApGlow 2.4s ease-in-out infinite;
}
@keyframes ncApGlow { 50% { box-shadow: 0 0 28px rgba(251, 191, 36, 0.22); } }
.nc-ap-head { display: flex; gap: 10px; margin-bottom: 12px; }
.nc-ap-ico {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: var(--nv-amber);
  color: #451a03;
  font-weight: 900;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.nc-ap-title { font-weight: 700; font-size: 13px; color: #fde68a; }
.nc-ap-reason { font-size: 12px; color: #d6c7a1; margin-top: 3px; line-height: 1.5; }
.nc-approval label { display: block; font-size: 11px; color: var(--nv-text-mute); margin-bottom: 5px; }
.nc-approval textarea,
.nc-approval input {
  width: 100%;
  box-sizing: border-box;
  border-radius: 8px;
  border: 1px solid var(--nv-border);
  background: rgba(2, 6, 23, 0.7);
  color: #e2e8f0;
  font-family: var(--nv-mono);
  font-size: 12px;
  padding: 8px 10px;
  outline: none;
  resize: vertical;
}
.nc-approval input { font-family: inherit; margin-top: 8px; }
.nc-approval textarea:focus,
.nc-approval input:focus { border-color: rgba(251, 191, 36, 0.5); }
.nc-ap-btns { display: flex; gap: 8px; margin-top: 10px; }
.nc-ap-btns button { height: 32px; padding: 0 16px; border-radius: 8px; font-size: 12px; font-weight: 600; cursor: pointer; border: 1px solid; }
.nc-ap-btns .ok { background: linear-gradient(90deg, #059669, #10b981); border-color: #34d399; color: #fff; }
.nc-ap-btns .no { background: transparent; border-color: rgba(248, 113, 113, 0.5); color: #fca5a5; }
.nc-ap-btns button:disabled { opacity: 0.5; cursor: wait; }

.nc-foot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 12px;
  padding-top: 9px;
  border-top: 1px dashed rgba(148, 163, 184, 0.14);
  font-size: 11px;
  color: var(--nv-text-mute);
  font-family: var(--nv-mono);
}
.nc-foot-sp { flex: 1; }
.nc-foot button {
  border: none;
  background: transparent;
  color: var(--nv-text-mute);
  cursor: pointer;
  font-size: 11px;
  padding: 2px 6px;
  border-radius: 5px;
}
.nc-foot button:hover:not(:disabled) { color: var(--nv-cyan); background: rgba(34, 211, 238, 0.08); }
.nc-foot button:disabled { opacity: 0.4; cursor: not-allowed; }
.nc-rag { padding: 1px 7px; border-radius: 4px; font-weight: 600; }
.nc-rag.hit { color: #6ee7b7; background: rgba(52, 211, 153, 0.12); }
.nc-rag.weak_hit { color: #fcd34d; background: rgba(251, 191, 36, 0.12); }
.nc-rag.no_hit { color: #fdba74; background: rgba(251, 146, 60, 0.12); }
.nc-rag.error { color: #fca5a5; background: rgba(248, 113, 113, 0.12); }
.nc-rag.off { color: #94a3b8; background: rgba(148, 163, 184, 0.1); }

.nc-tobottom {
  position: absolute;
  right: 28px;
  bottom: 140px;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: 1px solid var(--nv-border-hi);
  background: rgba(12, 19, 36, 0.9);
  color: var(--nv-cyan);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.4);
  z-index: 5;
}

/* 输入区 */
.nc-composer-wrap { padding: 10px 6% 18px; }
.nc-composer {
  position: relative;
  border-radius: 16px;
  padding: 12px 14px 10px;
  background: rgba(12, 19, 36, 0.85);
  border: 1px solid rgba(148, 163, 184, 0.2);
  transition: border-color 0.2s, box-shadow 0.2s;
}
.nc-composer:focus-within { border-color: rgba(56, 189, 248, 0.55); box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.08), 0 0 30px rgba(56, 189, 248, 0.08); }
.nc-composer.busy::before {
  content: '';
  position: absolute;
  inset: -1px;
  border-radius: 16px;
  padding: 1px;
  background: linear-gradient(90deg, #06b6d4, #8b5cf6, #06b6d4);
  background-size: 200% 100%;
  animation: ncShim 2s linear infinite;
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  -webkit-mask-composite: xor;
  mask-composite: exclude;
  pointer-events: none;
}
.nc-attach {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px 4px 4px;
  border-radius: 8px;
  background: rgba(56, 189, 248, 0.08);
  border: 1px solid rgba(56, 189, 248, 0.25);
  margin-bottom: 8px;
  font-size: 12px;
  color: var(--nv-text-dim);
}
.nc-attach img { width: 36px; height: 36px; object-fit: cover; border-radius: 6px; }
.nc-attach span { max-width: 180px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.nc-attach button { border: none; background: transparent; color: var(--nv-text-mute); cursor: pointer; font-size: 16px; }
.nc-composer textarea {
  width: 100%;
  box-sizing: border-box;
  border: none;
  outline: none;
  resize: none;
  background: transparent;
  color: var(--nv-text);
  font-size: 14px;
  line-height: 1.6;
  font-family: inherit;
  max-height: 200px;
}
.nc-composer textarea::placeholder { color: #4b5b75; }
.nc-cbar { display: flex; align-items: center; gap: 10px; margin-top: 6px; }
.nc-icon {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  border: 1px solid var(--nv-border);
  background: transparent;
  color: var(--nv-text-dim);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
}
.nc-icon:hover { color: var(--nv-cyan); border-color: var(--nv-border-hi); }
.nc-hint { font-size: 11px; color: #4b5b75; }
.nc-sp { flex: 1; }
.nc-count { font-size: 11px; color: #4b5b75; font-family: var(--nv-mono); }
.nc-send,
.nc-stop {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 16px;
  border-radius: 9px;
  border: none;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  color: #fff;
}
.nc-send { background: var(--nv-grad); box-shadow: 0 4px 16px rgba(56, 189, 248, 0.25); transition: transform 0.15s, box-shadow 0.15s; }
.nc-send:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 6px 22px rgba(139, 92, 246, 0.4); }
.nc-send:disabled { opacity: 0.35; cursor: not-allowed; box-shadow: none; }
.nc-stop { background: rgba(248, 113, 113, 0.15); border: 1px solid rgba(248, 113, 113, 0.45); color: #fecaca; }
.nc-stop-sq { width: 9px; height: 9px; border-radius: 2px; background: #f87171; animation: ncBreath 1.2s infinite; }

/* Markdown 正文 */
.nc-md { font-size: 14px; line-height: 1.75; color: #dbe4f0; word-break: break-word; }
.nc-md :deep(p) { margin: 0 0 10px; }
.nc-md :deep(p:last-child) { margin-bottom: 0; }
.nc-md :deep(h2),
.nc-md :deep(h3),
.nc-md :deep(h4),
.nc-md :deep(h5),
.nc-md :deep(h6) { margin: 14px 0 8px; color: #f1f5f9; line-height: 1.4; }
.nc-md :deep(h2) { font-size: 17px; }
.nc-md :deep(h3) { font-size: 15.5px; }
.nc-md :deep(h4) { font-size: 14.5px; }
.nc-md :deep(h3)::before { content: ''; display: inline-block; width: 3px; height: 13px; border-radius: 2px; background: var(--nv-grad); margin-right: 8px; vertical-align: -1px; }
.nc-md :deep(strong) { color: #f8fafc; font-weight: 700; }
.nc-md :deep(em) { color: #c4b5fd; }
.nc-md :deep(a) { color: #67e8f9; }
.nc-md :deep(ul),
.nc-md :deep(ol) { margin: 6px 0 10px; padding-left: 22px; }
.nc-md :deep(li) { margin: 3px 0; }
.nc-md :deep(li::marker) { color: var(--nv-cyan); }
.nc-md :deep(blockquote) { margin: 8px 0; padding: 6px 12px; border-left: 3px solid #a78bfa; background: rgba(167, 139, 250, 0.07); color: #c7d2fe; border-radius: 0 8px 8px 0; }
.nc-md :deep(hr) { border: none; border-top: 1px solid var(--nv-border); margin: 14px 0; }
.nc-md :deep(.md-ic) { font-family: var(--nv-mono); font-size: 12.5px; padding: 1px 6px; border-radius: 5px; background: rgba(56, 189, 248, 0.1); color: #7dd3fc; }
.nc-md :deep(.md-cite) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 15px;
  height: 15px;
  padding: 0 3px;
  margin: 0 2px;
  border-radius: 4px;
  font-size: 10px;
  font-weight: 700;
  color: #0b1220;
  background: var(--nv-cyan);
  cursor: pointer;
  vertical-align: 4px;
}
.nc-md :deep(.md-code) { margin: 10px 0; border-radius: 10px; overflow: hidden; border: 1px solid var(--nv-border); background: #050912; }
.nc-md :deep(.md-code-head) { display: flex; justify-content: space-between; align-items: center; padding: 5px 12px; font-size: 11px; color: var(--nv-text-mute); background: rgba(30, 41, 59, 0.5); font-family: var(--nv-mono); }
.nc-md :deep(.md-copy) { border: none; background: transparent; color: var(--nv-text-mute); cursor: pointer; font-size: 11px; }
.nc-md :deep(.md-copy:hover) { color: var(--nv-cyan); }
.nc-md :deep(pre) { margin: 0; padding: 12px 14px; overflow-x: auto; font-family: var(--nv-mono); font-size: 12.5px; line-height: 1.6; color: #cbd5e1; }
.nc-md :deep(.md-table-wrap) { overflow-x: auto; margin: 10px 0; border-radius: 10px; border: 1px solid var(--nv-border); }
.nc-md :deep(table) { border-collapse: collapse; width: 100%; font-size: 13px; }
.nc-md :deep(th) { background: rgba(56, 189, 248, 0.08); color: #bae6fd; text-align: left; font-weight: 600; }
.nc-md :deep(th),
.nc-md :deep(td) { padding: 7px 12px; border-bottom: 1px solid var(--nv-border); }
.nc-md :deep(tr:last-child td) { border-bottom: none; }
.nc-md.typing > :deep(*:last-child)::after {
  content: '';
  display: inline-block;
  width: 8px;
  height: 15px;
  margin-left: 3px;
  vertical-align: -2px;
  background: var(--nv-cyan);
  box-shadow: 0 0 8px var(--nv-cyan);
  animation: ncBlink 0.9s steps(2) infinite;
}
@keyframes ncBlink { 50% { opacity: 0; } }

@media (max-width: 1280px) {
  .nc { grid-template-columns: 220px minmax(0, 1fr) 330px; }
}
@media (max-width: 1050px) {
  .nc { grid-template-columns: minmax(0, 1fr) 320px; }
  .nc-side { display: none; }
}
</style>
