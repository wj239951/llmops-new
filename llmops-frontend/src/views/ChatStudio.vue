平台核心页面


模型选择
Prompt选择
RAG开关
用户输入(将用户输入与历史会话一同喂给模型)
思考过程展示
最终回答展示
Token统计
耗时统计
<template>
  <div>
    <h1>Chat Studio</h1>

    <div class="card">
      <el-alert
        title="默认走 DeepSeek 云端 API；部署环境有本地 Ollama 时可切本地通道。"
        type="info"
        show-icon
      />
      <el-form label-width="140px" style="margin-top: 18px">
        <el-form-item label="模型提供商">
          <el-select v-model="form.model_provider" style="width: 300px">
          <el-option label="本地 Ollama（qwen3:4b 等）" value="ollama" />
          <el-option label="DeepSeek 云端 API" value="deepseek" />
        </el-select>
        </el-form-item>

        <el-form-item label="模型名称">
          <el-select v-model="form.model_name" style="width: 300px">
            <el-option v-for="m in modelOptions" :key="m" :label="m" :value="m" />
          </el-select>
        </el-form-item>

        <el-form-item label="选择 Prompt">
          <el-select v-model="form.prompt_id" clearable style="width: 360px">
            <el-option
              v-for="p in prompts"
              :key="p.id"
              :label="p.name"
              :value="p.id"
              />
            </el-select>
           </el-form-item>

           <el-form-item label="Agent 模式">
            <el-switch v-model="form.use_agent" />
            <span class="rerank-hint">
              多步工具编排（RAG 检索 / 设备台账 / 备件库存 / 计算器 / 工单审批）
            </span>
           </el-form-item>
           <el-form-item v-if="form.use_agent && agentTools.length" label="可用工具">
            <div class="agent-tools-bar">
              <el-tag
                v-for="t in agentTools"
                :key="t.name"
                size="small"
                :type="t.requires_approval ? 'warning' : 'info'"
                style="margin-right: 6px; margin-bottom: 4px"
              >
                {{ t.name }}{{ t.requires_approval ? '（需审批）' : '' }}
              </el-tag>
            </div>
           </el-form-item>

           <el-form-item label="启用 RAG">
            <el-switch v-model="form.use_rag" :disabled="form.use_agent" />
           </el-form-item>
           <el-form-item label="启用精排">
            <el-switch v-model="form.use_rerank" :disabled="!form.use_rag && !form.use_agent" />
            <span class="rerank-hint">
              服务端精排：{{ serverRerankEnabled ? '可用' : '不可用（请求后会自动回退向量余弦）' }}
            </span>
           </el-form-item>
           <el-form-item label="输入清洗">
            <el-switch v-model="form.use_clean" />
            <span class="rerank-hint">
              服务端清洗：{{ cleanModeText }}
            </span>
           </el-form-item>
           <el-form-item v-if="showModelCleanSwitch" label="精细清洗">
            <el-switch v-model="form.use_clean_model" :disabled="!form.use_clean" />
            <span class="rerank-hint">
              模型通道较慢（GPU 约 0.5s），失败或服务端未允许时自动回退规则清洗
            </span>
           </el-form-item>
            <el-form-item label="会话历史">
              <el-select v-model="form.conversation_id" clearable style="width: 300px" @change="switchConversation">
                <el-option
                  v-for="c in conversations"
                  :key="c.id"
                  :label="c.title + '  (' + c.created_at.replace('T', ' ').slice(0, 16) + ')'"
                  :value="c.id"
                />
              </el-select>
              <el-button type="primary" plain size="small" style="margin-left: 10px" @click="newConversation">
                新建会话
              </el-button>
              <el-button type="danger" plain size="small" style="margin-left: 6px" @click="deleteCurrentConversation">
                删除会话
              </el-button>
            </el-form-item>
            <el-form-item label="启用记忆">
              <el-switch v-model="form.memory_enabled" />
            </el-form-item>
           <el-form-item label="用户输入">
            <el-input v-model="form.query" type="textarea" :rows="5" />
           </el-form-item>
           <el-form-item label="图片（可选）">
            <div class="img-input">
              <el-upload
                :auto-upload="false"
                :show-file-list="false"
                accept="image/*"
                :on-change="onImageChange"
              >
                <el-button>选择图片</el-button>
              </el-upload>
              <span v-if="imageName" class="img-name">{{ imageName }}</span>
              <el-button v-if="imageBase64" link type="danger" @click="clearImage">移除</el-button>
              <span v-if="imageInfo" class="img-hint">
                已识别 {{ imageInfo.chars }} 字（{{ imageInfo.ms }} ms{{ imageInfo.truncated ? '，已截断' : '' }}）
              </span>
            </div>
           </el-form-item>
          
        
           <el-button type="primary" :loading="loading" @click="submit">
            发送
           </el-button>
           <el-button v-if="loading" @click="cancel">
            取消
           </el-button>
           <el-alert
             v-if="loading"
             :title="streamPhase"
             type="info"
             :closable="false"
             show-icon
             style="margin-top: 12px"
           />
          </el-form>
         </div>
         <div class="card" v-if="pendingApproval">
            <h3>高危操作审批（Human-in-the-Loop）</h3>
            <el-alert
              :title="`Agent 请求执行写操作「${pendingApproval.tool_name}」：${pendingApproval.reason}`"
              type="warning"
              :closable="false"
              show-icon
              style="margin-bottom: 12px"
            />
            <el-form label-width="100px">
              <el-form-item label="执行参数">
                <el-input v-model="approvalArgsText" type="textarea" :rows="6" />
              </el-form-item>
              <el-form-item label="审批备注">
                <el-input v-model="approvalComment" placeholder="可选：填写批准或拒绝原因" />
              </el-form-item>
              <el-form-item>
                <el-button type="primary" :loading="approvalSubmitting" @click="handleApproval(true)">
                  批准执行
                </el-button>
                <el-button type="danger" plain :loading="approvalSubmitting" @click="handleApproval(false)">
                  拒绝
                </el-button>
              </el-form-item>
            </el-form>
         </div>
         <div class="card" v-if="agentSteps.length">
            <h3>Agent 执行轨迹（{{ agentRunId ? 'run=' + agentRunId.slice(0, 8) : '' }}）</h3>
            <div v-for="(st, idx) in agentSteps" :key="idx" class="agent-step-item">
              <div class="agent-step-head">
                <strong>Step {{ st.step }} · {{ st.tool_name }}</strong>
                <el-tag size="small" :type="agentStepTagType(st.status)" style="margin-left: 8px">
                  {{ st.status }}
                </el-tag>
                <span v-if="st.latency_ms" class="source-score">{{ st.latency_ms }}ms</span>
              </div>
              <div class="agent-step-body">参数：<code>{{ JSON.stringify(st.arguments) }}</code></div>
              <div v-if="st.result_preview" class="agent-step-body">结果：{{ st.result_preview }}</div>
              <div v-if="st.error" class="agent-step-err">错误：{{ st.error }}</div>
            </div>
         </div>
         <div class="card" v-if="messages.length">
            <h3>历史消息</h3>
            <div v-for="(msg, i) in messages" :key="i" class="message-item">
              <div class="message-user"><strong>用户：</strong>{{ msg.user_input }}</div>
              <div class="message-assistant"><strong>助手：</strong>{{ msg.assistant_output }}</div>
            </div>
         </div>
         <div class="card" v-if="reasoning">
            <h3>思考过程</h3>
            <el-input
              v-model="reasoning"
              type="textarea"
              :rows="10"
              readonly
              
              />
            </div>
            <div class="card" v-if="answer">
                <h3>最终回答</h3>
                <el-input
                v-model="answer"
                type="textarea"
                :rows="8"
                readonly
                />
                <el-alert
                :title="thought"
                type="info"
                style="margin-top: 10px;"
                />
                <el-alert
:title="meta"
type="success"
style="margin-top: 10px"
/>
                <el-alert
                  v-if="scoreMode"
                  :title="scoreModeText"
                  :type="scoreMode === 'rerank' ? 'success' : 'info'"
                  :closable="false"
                  style="margin-top: 8px"
                />
                <el-alert
                  v-if="cleanInfo && cleanInfo.changed"
                  :title="`输入已清洗（${cleanInfo.mode}，${cleanInfo.ms ?? 0}ms）：${cleanInfo.clean_query ?? ''}`"
                  type="success"
                  :closable="false"
                  style="margin-top: 8px"
                />
                <el-alert
                  v-if="cleanInfo && cleanInfo.fallback"
                  :title="cleanFallbackText"
                  type="warning"
                  :closable="false"
                  style="margin-top: 8px"
                />
                <el-alert
                  v-if="timingsText"
                  :title="`耗时拆解：${timingsText}`"
                  type="info"
                  :closable="false"
                  style="margin-top: 8px"
                />
                <el-alert
                  v-if="rerankRequested && rerankAvailable === false"
                  title="已请求精排，但服务端精排不可用，本次已回退为向量余弦"
                  type="warning"
                  :closable="false"
                  style="margin-top: 8px"
                />
<div style="margin-top: 12px">
  <el-alert
    v-if="ragStatus === 'off'"
    title="本次未启用 RAG"
    type="info"
    :closable="false"
  />
  <el-alert
    v-else-if="ragStatus === 'error'"
    title="向量检索失败，请检查向量服务后重试"
    type="error"
    :closable="false"
  />
  <el-alert
    v-else-if="ragStatus === 'no_hit'"
    title="本次未命中知识库"
    type="warning"
    :closable="false"
  />
  <template v-else-if="ragStatus === 'hit' || ragStatus === 'weak_hit'">
    <el-alert
      v-if="ragStatus === 'weak_hit'"
      title="弱命中：top1 相关度只是勉强过阈值，以下来源可能不构成可靠依据"
      type="warning"
      :closable="false"
      style="margin-bottom: 8px"
    />
    <el-button text type="primary" size="small" @click="sourcesExpanded = !sourcesExpanded">
      {{ sourcesExpanded ? '收起' : '展开' }} {{ sources.length }} 个参考来源
    </el-button>
    <div v-show="sourcesExpanded" style="margin-top: 8px">
      <div v-for="(s, i) in sources" :key="i" class="source-item">
        <span class="source-title">{{ s.title || '来源 ' + (i + 1) }}</span>
        <span v-if="s.score != null" class="source-score">score={{ s.score?.toFixed(4) }}</span>
        <a
          v-if="isHttpSource(s.source)"
          :href="s.source || undefined"
          target="_blank"
          rel="noopener noreferrer"
          class="source-link"
        >{{ s.source }}</a>
        <span v-else-if="s.source" class="source-file">{{ s.source }}</span>
        <p v-if="s.snippet" class="source-snippet">{{ s.snippet }}</p>
      </div>
    </div>
  </template>
</div>
</div>
</div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import type {
  AgentPendingApproval,
  AgentRunPayload,
  AgentStepItem,
  AgentToolInfo,
  ChatMessage,
  ChatRequestPayload,
  CleanInfo,
  Conversation,
  ImageInfo,
  PhaseTimings,
  Prompt,
  RagStatus,
  Source,
} from '../types'
import { getChatOptions, sendChat, sendChatStream } from '../api/chat'
import { approveAgentRunStream, listAgentTools, runAgent, runAgentStream } from '../api/agent'
import { listPrompts } from '../api/prompt'
import { listConversations, createConversation, getMessages, deleteConversation } from '../api/conversations'

const loading = ref(false)
const controller = ref<AbortController | null>(null)
const answer = ref('')
const reasoning = ref('')
const meta = ref('')
const thought = ref('')
const sources = ref<Source[]>([])
const sourcesExpanded = ref(false)
const ragStatus = ref<RagStatus>('off')
// 精排开关与服务端能力：serverRerankEnabled 来自 GET /chat/options（不触发模型加载）
const serverRerankEnabled = ref(false)
const serverRerankModel = ref('')
// 输入清洗：服务端默认模式 + 本次请求的清洗结果
const serverCleanMode = ref('off')
// 服务端是否允许请求级「精细清洗」（INPUT_CLEAN_MODEL_ALLOWED）；false 时按钮不显示
const serverCleanModelAllowed = ref(false)
const cleanInfo = ref<CleanInfo | null>(null)
const cleanModeText = computed(() => {
  if (serverCleanMode.value === 'model') return '模型（失败回退规则）'
  if (serverCleanMode.value === 'rule') return '规则清洗'
  return '未启用（可在 .env 里开 INPUT_CLEAN_MODE）'
})
// 默认通道本身已经是模型时，再给一个「精细清洗」开关没有意义
const showModelCleanSwitch = computed(
  () => serverCleanModelAllowed.value && serverCleanMode.value !== 'model'
)
// 回退提示要区分「服务端不允许」与「模型通道挂了」，两者用户的处理动作不同
const cleanFallbackText = computed(() => {
  const info = cleanInfo.value
  if (!info) return ''
  const tail = info.fallback === 'rule' ? '已回退规则清洗' : '本次未清洗'
  return info.fallback_reason === 'not_allowed'
    ? `输入清洗：服务端未允许精细清洗（${tail}）`
    : `输入清洗：模型通道不可用（${tail}）`
})
// 本次请求的实际打分信息（来自 meta / done / 非流式响应）
const scoreMode = ref('')
// 本次请求的阶段耗时文案（检索 / 精排 / 生成 / 首字），空串表示没有数据
const timingsText = ref('')
const rerankRequested = ref(false)
const rerankAvailable = ref<boolean | null>(null)
const scoreModeText = computed(() => {
  if (scoreMode.value === 'rerank') return '本次打分方式：精排（cross-encoder）'
  if (scoreMode.value === 'cosine') return '本次打分方式：向量余弦'
  return '本次打分方式：未启用（未走 RAG）'
})
const prompts = ref<Prompt[]>([])
const conversations = ref<Conversation[]>([])
const messages = ref<ChatMessage[]>([])
// 流式阶段提示（loading 时显示在发送/取消按钮下方）
const streamPhase = ref('正在准备…')
const imageBase64 = ref('')
const imageName = ref('')
const imageInfo = ref<ImageInfo | null>(null)
const agentTools = ref<AgentToolInfo[]>([])
const agentSteps = ref<AgentStepItem[]>([])
const agentRunId = ref('')
const pendingApproval = ref<AgentPendingApproval | null>(null)
const approvalArgsText = ref('')
const approvalComment = ref('')
const approvalSubmitting = ref(false)

const form = reactive({
  query: '请介绍一下你自己',
  prompt_id: undefined as number | undefined,
  model_provider: 'deepseek',
  model_name: 'deepseek-chat',
  use_agent: false,
  use_rag: true,
  use_rerank: false,
  use_clean: false,
  use_clean_model: false,
  memory_enabled: true,
  conversation_id: ''
})
const modelOptions = computed(() =>
  form.model_provider === 'ollama'
    ? ['qwen3:4b', 'qwen2.5:3b', 'qwen3:1.7b', 'deepseek-r1:7b']
    : ['deepseek-chat', 'deepseek-reasoner']
)
watch(
    () => form.model_provider,
    (value) => {
      form.model_name = value === 'ollama' ? 'qwen3:4b' : 'deepseek-chat'
    }
)
function isHttpSource(source: string | null | undefined): boolean {
  return !!source && /^https?:\/\//i.test(source)
}

/** 从 meta / done / 非流式响应里读取本次实际打分信息 */
function applyScoreInfo(info: {
  score_mode?: string | null
  rerank_requested?: boolean | null
  rerank_available?: boolean | null
}) {
  scoreMode.value = info.score_mode ?? ''
  rerankRequested.value = info.rerank_requested ?? false
  rerankAvailable.value = info.rerank_available ?? null
}

/** 从 meta / done / 非流式响应里读取本次输入清洗结果 */
function applyCleanInfo(info: { clean?: CleanInfo | null }) {
  cleanInfo.value = info.clean ?? null
}

/** 毫秒转短文本：1200 → 1.2s */
function fmtMs(ms?: number | null): string {
  if (!ms || ms <= 0) return ''
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`
}

/** 阶段耗时拆解：检索 / 精排 / 生成 / 首字，只显示有值的项 */
function formatTimings(t?: PhaseTimings | null): string {
  if (!t) return ''
  return [
    t.retrieve_ms ? `检索 ${fmtMs(t.retrieve_ms)}` : '',
    t.rerank_ms ? `精排 ${fmtMs(t.rerank_ms)}` : '',
    t.llm_ms ? `生成 ${fmtMs(t.llm_ms)}` : '',
    t.first_token_ms ? `首字 ${fmtMs(t.first_token_ms)}` : '',
  ].filter(Boolean).join(' · ')
}

/** 把后端 status 事件的 phase 翻译成用户可读的阶段文案 */
function streamPhaseText(phase: 'preparing' | 'retrieving' | 'generating'): string {
  if (phase === 'retrieving') return '正在检索知识库…'
  if (phase === 'generating') return '正在生成…'
  return '正在准备…'
}
async function loadPrompts() {prompts.value = await listPrompts()
}
async function loadConversations() {
  conversations.value = await listConversations()
}
async function loadChatOptions() {
  try {
    const opts = await getChatOptions()
    serverRerankEnabled.value = opts.rerank_enabled
    serverRerankModel.value = opts.rerank_model
    form.use_rerank = opts.rerank_enabled
    serverCleanMode.value = opts.clean_mode ?? 'off'
    serverCleanModelAllowed.value = opts.clean_model_allowed ?? false
    form.use_clean = Boolean(opts.clean_enabled)
  } catch {
    // 可选接口失败不影响聊天；开关保持关闭并显示不可用
    serverRerankEnabled.value = false
    serverCleanMode.value = 'off'
    serverCleanModelAllowed.value = false
  }
}
async function newConversation() {
  const newConv = await createConversation()
  conversations.value.unshift(newConv)
  form.conversation_id = newConv.id
  messages.value = []
  answer.value = ''
  reasoning.value = ''
  thought.value = ''
  meta.value = ''
  sources.value = []
  ragStatus.value = 'off'
  imageInfo.value = null
  scoreMode.value = ''
  timingsText.value = ''
  rerankRequested.value = false
  rerankAvailable.value = null
  cleanInfo.value = null
  resetAgentState()
}
async function switchConversation() {
  if (!form.conversation_id) {
    messages.value = []
    return
  }
  try {
    const res = await getMessages(form.conversation_id)
    messages.value = res
  } catch {
    messages.value = []
  }
}
async function deleteCurrentConversation() {
  if (!form.conversation_id) return
  await deleteConversation(form.conversation_id)
  form.conversation_id = ''
  messages.value = []
  answer.value = ''
  reasoning.value = ''
  thought.value = ''
  meta.value = ''
  sources.value = []
  ragStatus.value = 'off'
  scoreMode.value = ''
  timingsText.value = ''
  rerankRequested.value = false
  rerankAvailable.value = null
  cleanInfo.value = null
  resetAgentState()
  await loadConversations()
}
function resetAgentState() {
  agentSteps.value = []
  agentRunId.value = ''
  pendingApproval.value = null
  approvalArgsText.value = ''
  approvalComment.value = ''
}
function agentStepTagType(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'ok') return 'success'
  if (status === 'awaiting_approval') return 'warning'
  if (status === 'error' || status === 'validation_error' || status === 'rejected' || status === 'guardrail') return 'danger'
  return 'info'
}
function previewJson(val: unknown): string {
  const s = JSON.stringify(val ?? {})
  return s.length <= 220 ? s : `${s.slice(0, 220)}...`
}
async function loadAgentTools() {
  try {
    agentTools.value = await listAgentTools()
  } catch {
    agentTools.value = []
  }
}
async function submitAgent() {
  const ctrl = new AbortController()
  controller.value = ctrl
  const payload: AgentRunPayload = {
    query: form.query,
    conversation_id: form.conversation_id || null,
    memory_enabled: form.memory_enabled,
    model_provider: form.model_provider,
    model_name: form.model_name,
    use_rerank: form.use_rerank,
    use_clean: form.use_clean,
    image_base64: imageBase64.value || null,
    require_approval: true,
  }

  let hasSubstantive = false
  let doneReceived = false
  let streamBusinessError = false

  try {
    try {
      await runAgentStream(
        payload,
        {
          onStatus(phase) {
            streamPhase.value = phase === 'preparing' ? 'Agent 准备上下文…' : `Agent 阶段：${phase}`
          },
          onMeta(m) {
            if (m.run_id) agentRunId.value = m.run_id
            if (m.conversation_id) form.conversation_id = m.conversation_id
            meta.value = `${m.model_provider ?? form.model_provider} / ${m.model_name ?? form.model_name}`
          },
          onStep(s) {
            streamPhase.value = `Agent 第 ${s.step}/${s.max_steps} 步（${s.phase}）…`
          },
          onToolCall(ev) {
            hasSubstantive = true
            agentSteps.value.push({
              step: ev.step,
              tool_name: ev.name,
              arguments: typeof ev.arguments === 'object' && ev.arguments !== null ? (ev.arguments as Record<string, unknown>) : { raw: ev.arguments },
              status: 'running',
              latency_ms: 0,
              result_preview: '',
            })
          },
          onToolResult(ev) {
            hasSubstantive = true
            const target = [...agentSteps.value].reverse().find((s) => s.tool_name === ev.name && s.step === ev.step)
            if (target) {
              target.status = ev.status
              target.latency_ms = ev.latency_ms
              target.result_preview = previewJson(ev.result)
            }
          },
          onApprovalRequired(pending) {
            hasSubstantive = true
            pendingApproval.value = pending
            approvalArgsText.value = JSON.stringify(pending.arguments, null, 2)
            approvalComment.value = ''
            agentSteps.value.push({
              step: pending.step,
              tool_name: pending.tool_name,
              arguments: pending.arguments,
              status: 'awaiting_approval',
              latency_ms: 0,
              result_preview: '等待人工审批确认',
            })
          },
          onReasoning(delta) {
            hasSubstantive = true
            reasoning.value += delta
          },
          onDelta(content) {
            hasSubstantive = true
            answer.value += content
          },
          onDone(d) {
            doneReceived = true
            agentRunId.value = d.run_id
            if (d.conversation_id) form.conversation_id = d.conversation_id
            agentSteps.value = d.steps ?? agentSteps.value
            sources.value = d.sources ?? []
            ragStatus.value = d.rag_status ?? 'off'
            if (d.pending_approval) {
              pendingApproval.value = d.pending_approval
              approvalArgsText.value = JSON.stringify(d.pending_approval.arguments, null, 2)
              streamPhase.value = '等待人工审批确认…'
            } else {
              pendingApproval.value = null
              answer.value = d.answer
              reasoning.value = d.reasoning ?? reasoning.value
              thought.value = `Agent 已完成（状态：${d.status}，共 ${d.steps?.length ?? 0} 次工具调用）`
              meta.value = `${d.model_provider} / ${d.model_name} / tokens=${d.total_tokens} / ${d.latency_ms}ms`
            }
          },
          onError(msg) {
            streamBusinessError = true
            ElMessage.error(msg || 'Agent 流式运行失败')
          },
        },
        ctrl.signal,
      )
    } catch (err) {
      if (ctrl.signal.aborted) throw err
      if (hasSubstantive) {
        ElMessage.error(err instanceof Error ? err.message : 'Agent 流式请求失败')
      }
    }

    if (!doneReceived && !streamBusinessError && !hasSubstantive && !ctrl.signal.aborted) {
      const res = await runAgent(payload, ctrl.signal)
      agentRunId.value = res.run_id
      agentSteps.value = res.steps ?? []
      sources.value = res.sources ?? []
      ragStatus.value = res.rag_status ?? 'off'
      if (res.pending_approval) {
        pendingApproval.value = res.pending_approval
        approvalArgsText.value = JSON.stringify(res.pending_approval.arguments, null, 2)
      } else {
        answer.value = res.answer
        reasoning.value = res.reasoning ?? ''
        thought.value = `Agent 已完成（状态：${res.status}）`
        meta.value = `${res.model_provider} / ${res.model_name} / tokens=${res.total_tokens} / ${res.latency_ms}ms`
      }
    }

    if (!pendingApproval.value) {
      await loadConversations()
      if (form.conversation_id) await switchConversation()
    }
  } catch {
    if (ctrl.signal.aborted && !hasSubstantive) {
      answer.value = '已取消'
    }
  } finally {
    loading.value = false
    if (!pendingApproval.value) streamPhase.value = ''
    controller.value = null
  }
}
async function handleApproval(approved: boolean) {
  if (!pendingApproval.value) return
  let modifiedArgs: Record<string, unknown> | undefined
  if (approved && approvalArgsText.value.trim()) {
    try {
      modifiedArgs = JSON.parse(approvalArgsText.value) as Record<string, unknown>
    } catch {
      ElMessage.error('执行参数不是合法 JSON，请检查后重试')
      return
    }
  }
  const runId = pendingApproval.value.run_id
  approvalSubmitting.value = true
  streamPhase.value = approved ? '已批准，正在继续执行…' : '已拒绝，正在通知 Agent…'
  try {
    await approveAgentRunStream(
      runId,
      { approved, modified_args: modifiedArgs, comment: approvalComment.value || undefined },
      {
        onStep(s) {
          streamPhase.value = `Agent 第 ${s.step}/${s.max_steps} 步（${s.phase}）…`
        },
        onToolCall(ev) {
          agentSteps.value.push({
            step: ev.step,
            tool_name: ev.name,
            arguments: typeof ev.arguments === 'object' && ev.arguments !== null ? (ev.arguments as Record<string, unknown>) : { raw: ev.arguments },
            status: 'running',
            latency_ms: 0,
            result_preview: '',
          })
        },
        onToolResult(ev) {
          const target = [...agentSteps.value].reverse().find((s) => s.tool_name === ev.name && s.step === ev.step)
          if (target) {
            target.status = ev.status
            target.latency_ms = ev.latency_ms
            target.result_preview = previewJson(ev.result)
          }
        },
        onReasoning(delta) {
          reasoning.value += delta
        },
        onDelta(content) {
          answer.value += content
        },
        onDone(d) {
          pendingApproval.value = null
          agentSteps.value = d.steps ?? agentSteps.value
          sources.value = d.sources ?? []
          ragStatus.value = d.rag_status ?? 'off'
          answer.value = d.answer
          reasoning.value = d.reasoning ?? reasoning.value
          thought.value = `Agent 已完成（状态：${d.status}，共 ${d.steps?.length ?? 0} 次工具调用）`
          meta.value = `${d.model_provider} / ${d.model_name} / tokens=${d.total_tokens} / ${d.latency_ms}ms`
        },
        onError(msg) {
          ElMessage.error(msg || '审批恢复失败')
        },
      },
    )
    await loadConversations()
    if (form.conversation_id) await switchConversation()
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '审批恢复请求失败')
  } finally {
    approvalSubmitting.value = false
    streamPhase.value = ''
  }
}
async function submit() {
  loading.value = true
  streamPhase.value = '正在准备…'
  answer.value = ''
  reasoning.value = ''
  thought.value = ''
  meta.value = ''
  sources.value = []
  sourcesExpanded.value = false
  ragStatus.value = 'off'
  scoreMode.value = ''
  timingsText.value = ''
  rerankRequested.value = false
  rerankAvailable.value = null
  cleanInfo.value = null
  resetAgentState()
  if (form.use_agent) {
    await submitAgent()
    return
  }
  const ctrl = new AbortController()
  // RAG 关闭时精排无意义，显式传 null 表示"本次不干预，跟随服务端"
  const payload: ChatRequestPayload = {
    ...form,
    use_rerank: form.use_rag ? form.use_rerank : null,
    // 清洗与 RAG 无关，任何时候都按开关显式下发（false 表示本次不要清洗）
    use_clean: form.use_clean,
    // 清洗关掉时通道开关无意义，显式传 false，避免服务端要做一次「被忽略」的判断
    use_clean_model: form.use_clean && form.use_clean_model,
    // 图片：base64 直接随请求发，服务端 OCR 后与 query 合并检索
    image_base64: imageBase64.value || null,
  }
  controller.value = ctrl

  // 是否已收到实质输出（reasoning/delta）：决定传输失败后能否安全降级到非流式
  let hasSubstantiveOutput = false
  // 是否收到 done：只有 done 才算流式正常完成
  let doneReceived = false
  let streamError = ''
  // SSE error 事件表示服务端已经处理过这次请求，不能再自动打一遍非流式
  let streamBusinessError = false

  try {
    try {
      await sendChatStream(
        payload,
        {
          onStatus(phase) {
            streamPhase.value = streamPhaseText(phase)
          },
          onMeta(m) {
            if (m.conversation_id) form.conversation_id = m.conversation_id
            sources.value = m.sources ?? []
            ragStatus.value = m.rag_status ?? 'off'
            meta.value = `${m.model_provider} / ${m.model_name}`
            applyScoreInfo(m)
            applyCleanInfo(m)
            imageInfo.value = m.image ?? null
          },
          onReasoning(delta) {
            hasSubstantiveOutput = true
            reasoning.value += delta
          },
          onDelta(content) {
            hasSubstantiveOutput = true
            answer.value += content
          },
          onDone(d) {
            doneReceived = true
            answer.value = d.answer
            reasoning.value = d.reasoning ?? ''
            thought.value = d.thought
            sources.value = d.sources ?? []
            ragStatus.value = d.rag_status ?? 'off'
            if (d.conversation_id) form.conversation_id = d.conversation_id
            meta.value = `${d.model_provider} / ${d.model_name} / tokens=${d.total_tokens} / ${d.latency_ms}ms`
            applyScoreInfo(d)
            applyCleanInfo(d)
            imageInfo.value = d.image ?? null
            timingsText.value = formatTimings(d.timings)
          },
          onError(message) {
            streamBusinessError = true
            streamError = message || '流式生成失败'
            ElMessage.error(streamError)
          },
        },
        ctrl.signal,
      )
    } catch (error) {
      if (ctrl.signal.aborted) throw error
      streamError = error instanceof Error ? error.message : '流式请求失败'
      // 已经有部分输出时及时提示；首包前的失败交给下面的降级分支统一提示
      if (hasSubstantiveOutput) ElMessage.error(streamError)
    }

    if (ctrl.signal.aborted) {
      if (!hasSubstantiveOutput) answer.value = '已取消'
      return
    }

    if (!doneReceived && !streamBusinessError) {
      if (!hasSubstantiveOutput) {
        // 连接层失败、且没有收到业务 error：流式通道不可用时才降级一次
        ElMessage.warning('流式输出不可用，已自动降级为非流式请求')
        streamPhase.value = '正在重试（非流式）…'
        const res = await sendChat(payload, ctrl.signal)
        answer.value = res.answer
        reasoning.value = res.reasoning ?? ''
        thought.value = res.thought
        sources.value = res.sources ?? []
        ragStatus.value = res.rag_status ?? 'off'
        meta.value = `${res.model_provider} / ${res.model_name} / tokens=${res.total_tokens} / ${res.latency_ms}ms`
        applyScoreInfo(res)
        applyCleanInfo(res)
        timingsText.value = formatTimings(res.timings)
      } else if (!streamError) {
        // 已经有内容但流没给 done 就断开：保留已有内容，提示可能不完整
        ElMessage.error('流式输出中断，回答可能不完整')
      }
    }

    streamPhase.value = '正在整理结果…'
    await loadConversations()
    if (form.conversation_id) {
      await switchConversation()
    }
  } catch {
    if (ctrl.signal.aborted) {
      if (!hasSubstantiveOutput) answer.value = '已取消'
    }
    // 其它错误：流式路径上面已用 ElMessage 提示；降级 sendChat 的错误由 request.ts 拦截器统一 toast
  } finally {
    loading.value = false
    streamPhase.value = ''
    controller.value = null
  }
}

function onImageChange(uploadFile: any) {
  const file = uploadFile?.raw as File | undefined
  if (!file) return
  if (file.size > 8 * 1024 * 1024) {
    ElMessage.error('图片不能超过 8MB')
    return
  }
  const reader = new FileReader()
  reader.onload = () => {
    imageBase64.value = String(reader.result || '')
    imageName.value = file.name
    imageInfo.value = null
  }
  reader.readAsDataURL(file)
}

function clearImage() {
  imageBase64.value = ''
  imageName.value = ''
  imageInfo.value = null
}

function cancel() {
  controller.value?.abort()
}
onMounted(() => { loadPrompts(); loadConversations(); loadChatOptions(); loadAgentTools() })
</script>

<style scoped>
.img-input {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.img-name {
  font-size: 13px;
  color: #606266;
  max-width: 260px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.img-hint {
  font-size: 12px;
  color: #909399;
}

.rerank-hint {
  margin-left: 10px;
  font-size: 12px;
  color: #909399;
}
.source-item {
  padding: 8px 0;
  border-bottom: 1px solid #eee;
}
.source-title {
  font-weight: 600;
  font-size: 14px;
}
.source-score {
  margin-left: 8px;
  font-size: 12px;
  color: #909399;
}
.source-link {
  display: block;
  font-size: 12px;
  color: #409eff;
  word-break: break-all;
}
.source-file {
  display: block;
  font-size: 12px;
  color: #606266;
  word-break: break-all;
}
.source-snippet {
  font-size: 13px;
  color: #666;
  margin: 4px 0 0;
}
.message-item {
  padding: 10px 0;
  border-bottom: 1px solid #eee;
}
.message-user {
  margin-bottom: 6px;
  color: #333;
}
.message-assistant {
  color: #555;
  white-space: pre-wrap;
}
.agent-tools-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
}
.agent-step-item {
  padding: 10px 12px;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  margin-bottom: 8px;
  background: #fafafa;
}
.agent-step-head {
  display: flex;
  align-items: center;
  margin-bottom: 4px;
}
.agent-step-body {
  font-size: 13px;
  color: #606266;
  margin-top: 2px;
  word-break: break-all;
}
.agent-step-err {
  font-size: 13px;
  color: #f56c6c;
  margin-top: 2px;
}
</style>
