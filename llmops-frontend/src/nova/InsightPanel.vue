<template>
  <div class="ip">
    <div class="ip-head">
      <div class="ip-title">
        <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 12h-4l-3 9L9 3l-3 9H2" /></svg>
        实时链路洞察
      </div>
      <span v-if="msg" class="ip-state" :class="stateKey">{{ stateLabel }}</span>
    </div>

    <div v-if="!msg" class="ip-empty">
      <div class="ip-empty-radar"><i /><i /><i /></div>
      <p>发送一条消息后，这里会实时展示<br />检索 → 精排 → 生成 的全链路数据</p>
    </div>

    <div v-else-if="msg.mode === 'history'" class="ip-empty">
      <div class="ip-empty-radar"><i /><i /><i /></div>
      <p>历史消息不含链路观测数据<br />可在「运行日志」中查看该会话的调用记录</p>
    </div>

    <div v-else class="ip-scroll">
      <!-- 指标卡 -->
      <div class="ip-metrics">
        <div class="ip-metric">
          <span>首字延迟 TTFT</span>
          <b :class="ttftClass">{{ ttftVal }}</b>
        </div>
        <div class="ip-metric">
          <span>{{ msg.streaming ? '已用时' : '端到端耗时' }}</span>
          <b>{{ fmtMs(elapsed) }}</b>
        </div>
        <div class="ip-metric">
          <span>输出速度</span>
          <b>{{ avgSpeed }}<small> 字/s</small></b>
        </div>
        <div class="ip-metric">
          <span>Tokens</span>
          <b>{{ msg.tokens || (msg.streaming ? '…' : '—') }}</b>
        </div>
      </div>

      <!-- 速度火花线 -->
      <div class="ip-card">
        <div class="ip-card-h">
          <span>流式吞吐</span>
          <em>峰值 {{ peakSpeed }} 字/s · 共 {{ msg.charsOut }} 字</em>
        </div>
        <svg class="ip-spark" viewBox="0 0 320 60" preserveAspectRatio="none">
          <defs>
            <linearGradient id="ipSparkFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stop-color="#22d3ee" stop-opacity="0.45" />
              <stop offset="1" stop-color="#22d3ee" stop-opacity="0" />
            </linearGradient>
            <linearGradient id="ipSparkLine" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0" stop-color="#22d3ee" />
              <stop offset="1" stop-color="#a78bfa" />
            </linearGradient>
          </defs>
          <line v-for="g in 3" :key="g" x1="0" x2="320" :y1="g * 15" :y2="g * 15" class="ip-grid" />
          <path v-if="spark.area" :d="spark.area" fill="url(#ipSparkFill)" />
          <path v-if="spark.line" :d="spark.line" fill="none" stroke="url(#ipSparkLine)" stroke-width="1.8" stroke-linejoin="round" />
          <circle v-if="spark.last && msg.streaming" :cx="spark.last[0]" :cy="spark.last[1]" r="3" class="ip-spark-dot" />
          <text v-if="!spark.line" x="160" y="34" text-anchor="middle" class="ip-spark-empty">等待首个 token…</text>
        </svg>
      </div>

      <!-- 链路节点 -->
      <div class="ip-card">
        <div class="ip-card-h">
          <span>{{ msg.mode === 'agent' ? 'Agent 执行图' : '处理链路' }}</span>
          <em v-if="msg.mode === 'agent' && msg.agentStep">step {{ msg.agentStep.step }}/{{ msg.agentStep.max }}</em>
        </div>
        <div class="ip-flow">
          <div v-for="(s, i) in stages" :key="s.key" class="ip-node" :class="s.state">
            <div class="ip-node-rail">
              <div class="ip-node-dot">
                <svg v-if="s.state === 'done'" viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" stroke-width="3.5"><path d="M5 12l5 5L20 7" /></svg>
                <svg v-else-if="s.state === 'error'" viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" stroke-width="3.5"><path d="M6 6l12 12M18 6L6 18" /></svg>
                <span v-else-if="s.state === 'warn'">!</span>
                <span v-else>{{ i + 1 }}</span>
              </div>
              <div v-if="i < stages.length - 1" class="ip-node-line" :class="{ flowing: s.state === 'active', lit: s.state === 'done' || s.state === 'warn' }" />
            </div>
            <div class="ip-node-body">
              <div class="ip-node-top">
                <span class="ip-node-label">{{ s.label }}</span>
                <span v-if="s.ms" class="ip-node-ms">{{ fmtMs(s.ms) }}</span>
              </div>
              <div v-if="s.sub" class="ip-node-sub">{{ s.sub }}</div>
              <div v-if="s.detail" class="ip-node-detail">{{ s.detail }}</div>
            </div>
          </div>
        </div>
      </div>

      <!-- 耗时瀑布 -->
      <div v-if="waterfall.segs.length" class="ip-card">
        <div class="ip-card-h">
          <span>耗时拆解</span>
          <em>{{ waterfall.source }}</em>
        </div>
        <div class="ip-wf">
          <div class="ip-wf-bar">
            <div
              v-for="sg in waterfall.segs"
              :key="sg.key"
              class="ip-wf-seg"
              :style="{ width: sg.pct + '%', background: sg.color }"
              :title="`${sg.label} ${fmtMs(sg.ms)}`"
            />
            <div v-if="waterfall.ttftPct != null" class="ip-wf-ttft" :style="{ left: waterfall.ttftPct + '%' }">
              <span>首字</span>
            </div>
          </div>
          <div class="ip-wf-legend">
            <div v-for="sg in waterfall.segs" :key="sg.key">
              <i :style="{ background: sg.color }" />{{ sg.label }}
              <b>{{ fmtMs(sg.ms) }}</b>
              <em>{{ sg.pct.toFixed(0) }}%</em>
            </div>
          </div>
        </div>
      </div>

      <!-- 知识命中 -->
      <div v-if="msg.flags.rag || msg.sources.length" class="ip-card">
        <div class="ip-card-h">
          <span>知识命中</span>
          <em>{{ scoreModeLabel }}</em>
        </div>
        <div class="ip-rag-top">
          <svg class="ip-ring" viewBox="0 0 64 64">
            <circle cx="32" cy="32" r="26" class="ip-ring-bg" />
            <circle
              cx="32"
              cy="32"
              r="26"
              class="ip-ring-fg"
              :class="msg.ragStatus"
              :stroke-dasharray="`${ringLen} 999`"
              transform="rotate(-90 32 32)"
            />
            <text x="32" y="30" text-anchor="middle" class="ip-ring-num">{{ top1Text }}</text>
            <text x="32" y="43" text-anchor="middle" class="ip-ring-cap">TOP1</text>
          </svg>
          <div class="ip-rag-info">
            <span class="ip-rag-badge" :class="msg.ragStatus">{{ ragLabel }}</span>
            <div class="ip-rag-desc">{{ ragDesc }}</div>
            <div v-if="threshold" class="ip-rag-thr">阈值 <b>{{ threshold.toFixed(3) }}</b> · 命中 {{ passCount }}/{{ msg.sources.length }}</div>
          </div>
        </div>
        <div v-if="msg.sources.length" class="ip-src-list">
          <div
            v-for="(s, i) in msg.sources"
            :key="i"
            class="ip-src"
            :class="{ open: openSrc === i, flash: flashSrc === i }"
            @click="openSrc = openSrc === i ? -1 : i"
          >
            <div class="ip-src-top">
              <span class="ip-src-idx">{{ i + 1 }}</span>
              <span class="ip-src-title">{{ s.title || '来源 ' + (i + 1) }}</span>
              <span v-if="s.score != null" class="ip-src-score">{{ s.score.toFixed(3) }}</span>
            </div>
            <div class="ip-src-bar">
              <div class="ip-src-fill" :class="{ below: threshold && s.score != null && s.score < threshold }" :style="{ width: barPct(s.score) + '%' }" />
              <div v-if="threshold" class="ip-src-thr" :style="{ left: barPct(threshold) + '%' }" />
            </div>
            <div v-if="openSrc === i" class="ip-src-snip">
              <div v-if="s.source" class="ip-src-from">
                <a v-if="/^https?:\/\//i.test(s.source)" :href="s.source" target="_blank" rel="noopener noreferrer" @click.stop>{{ s.source }}</a>
                <span v-else>{{ s.source }}</span>
              </div>
              {{ s.snippet }}
            </div>
          </div>
        </div>
        <div v-else-if="!msg.streaming" class="ip-muted">无可用来源片段</div>
      </div>

      <!-- Agent 轨迹 -->
      <div v-if="msg.mode === 'agent' && msg.steps.length" class="ip-card">
        <div class="ip-card-h">
          <span>工具调用轨迹</span>
          <em v-if="msg.runId">run {{ msg.runId.slice(0, 8) }}</em>
        </div>
        <div class="ip-steps">
          <div v-for="(st, i) in msg.steps" :key="i" class="ip-step" :class="stepState(st.status)" @click="openStep = openStep === i ? -1 : i">
            <div class="ip-step-top">
              <span class="ip-step-n">S{{ st.step }}</span>
              <span class="ip-step-name">{{ st.tool_name }}</span>
              <span class="ip-step-st">{{ st.status }}</span>
              <span v-if="st.latency_ms" class="ip-step-ms">{{ fmtMs(st.latency_ms) }}</span>
            </div>
            <div class="ip-step-lat">
              <div :style="{ width: stepPct(st.latency_ms) + '%' }" />
            </div>
            <div v-if="openStep === i" class="ip-step-detail">
              <div><b>参数</b><code>{{ JSON.stringify(st.arguments, null, 2) }}</code></div>
              <div v-if="st.result_preview"><b>结果</b><code>{{ st.result_preview }}</code></div>
              <div v-if="st.error" class="ip-step-err"><b>错误</b>{{ st.error }}</div>
            </div>
          </div>
        </div>
      </div>

      <!-- 输入处理 -->
      <div v-if="msg.clean || msg.imageInfo || msg.promptName" class="ip-card">
        <div class="ip-card-h"><span>输入处理</span></div>
        <div v-if="msg.promptName" class="ip-kv"><span>Prompt</span><b>{{ msg.promptName }}</b></div>
        <template v-if="msg.clean">
          <div class="ip-kv"><span>清洗通道</span><b>{{ msg.clean.mode }}{{ msg.clean.fallback ? ` → 回退 ${msg.clean.fallback}` : '' }}</b></div>
          <div class="ip-kv"><span>结果</span><b>{{ msg.clean.changed ? '已改写' : msg.clean.applied ? '无需改写' : '未执行' }}{{ msg.clean.ms ? ` · ${msg.clean.ms}ms` : '' }}</b></div>
          <div v-if="msg.clean.clean_query" class="ip-clean-q">{{ msg.clean.clean_query }}</div>
        </template>
        <template v-if="msg.imageInfo">
          <div class="ip-kv"><span>图片 OCR</span><b>{{ msg.imageInfo.engine }} · {{ msg.imageInfo.chars }} 字 · {{ msg.imageInfo.ms }}ms</b></div>
          <div v-if="msg.imageInfo.text" class="ip-clean-q">{{ msg.imageInfo.text }}</div>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import type { NovaMsg } from './novaTypes'
import { fmtMs } from './novaTypes'

const props = defineProps<{
  msg: NovaMsg | null
  thrCosine: number
  thrRerank: number
  highlight: { msgId: number; index: number; tick: number } | null
}>()

const openSrc = ref(-1)
const flashSrc = ref(-1)
const openStep = ref(-1)

// ---- 实时时钟：流式期间每 100ms 刷新一次已用时 ----
const now = ref(performance.now())
let clock: number | undefined
watch(
  () => props.msg?.streaming,
  (live) => {
    window.clearInterval(clock)
    clock = undefined
    if (live) clock = window.setInterval(() => (now.value = performance.now()), 100)
  },
  { immediate: true },
)
onBeforeUnmount(() => window.clearInterval(clock))

watch(
  () => props.msg?.id,
  () => {
    openSrc.value = -1
    openStep.value = -1
  },
)
watch(
  () => props.highlight?.tick,
  () => {
    const h = props.highlight
    if (!h || !props.msg || h.msgId !== props.msg.id) return
    openSrc.value = h.index
    flashSrc.value = h.index
    window.setTimeout(() => (flashSrc.value = -1), 1200)
  },
)

const stateKey = computed(() => {
  const m = props.msg
  if (!m) return ''
  if (m.mode === 'history') return 'hist'
  if (m.phase === 'awaiting') return 'wait'
  if (m.streaming) return 'live'
  if (m.phase === 'error') return 'err'
  if (m.phase === 'cancelled') return 'cancel'
  return 'done'
})
const stateLabelMap: Record<string, string> = { hist: 'HISTORY', wait: 'AWAITING', live: 'LIVE', err: 'ERROR', cancel: 'STOPPED', done: 'DONE' }
const stateLabel = computed(() => stateLabelMap[stateKey.value] ?? '')

const elapsed = computed(() => {
  const m = props.msg
  if (!m || !m.startedAt) return 0
  if (!m.streaming && m.latency) return m.latency
  const end = m.endedAt || now.value
  return Math.max(0, end - m.startedAt)
})
const ttftVal = computed(() => {
  const m = props.msg
  if (!m) return '—'
  const v = m.serverTtft || m.ttft
  if (v) return fmtMs(v)
  return m.streaming ? fmtMs(now.value - m.startedAt) : '—'
})
const ttftClass = computed(() => {
  const m = props.msg
  const v = m ? m.serverTtft || m.ttft : null
  if (!v) return 'pending'
  return v < 1500 ? 'good' : v < 4000 ? 'mid' : 'slow'
})
const avgSpeed = computed(() => {
  const m = props.msg
  if (!m || !m.firstAt || !m.charsOut) return '—'
  const end = m.endedAt || now.value
  const sec = (end - m.firstAt) / 1000
  return sec > 0.2 ? Math.round(m.charsOut / sec) : '—'
})
const peakSpeed = computed(() => (props.msg?.speed.length ? Math.max(...props.msg.speed) : 0))

const spark = computed(() => {
  const pts = props.msg?.speed ?? []
  if (pts.length < 2) return { line: '', area: '', last: null as [number, number] | null }
  const max = Math.max(...pts, 10)
  const n = Math.max(pts.length, 30)
  const xy = pts.map((v, i) => [(i / (n - 1)) * 320, 56 - (v / max) * 50] as [number, number])
  // 平滑曲线（Catmull-Rom → Bezier）
  let d = `M${xy[0]![0].toFixed(1)},${xy[0]![1].toFixed(1)}`
  for (let i = 0; i < xy.length - 1; i++) {
    const p0 = xy[i - 1] ?? xy[i]!
    const p1 = xy[i]!
    const p2 = xy[i + 1]!
    const p3 = xy[i + 2] ?? p2
    const c1x = p1[0] + (p2[0] - p0[0]) / 6
    const c1y = p1[1] + (p2[1] - p0[1]) / 6
    const c2x = p2[0] - (p3[0] - p1[0]) / 6
    const c2y = p2[1] - (p3[1] - p1[1]) / 6
    d += ` C${c1x.toFixed(1)},${c1y.toFixed(1)} ${c2x.toFixed(1)},${c2y.toFixed(1)} ${p2[0].toFixed(1)},${p2[1].toFixed(1)}`
  }
  const last = xy[xy.length - 1]!
  return { line: d, area: `${d} L${last[0].toFixed(1)},60 L0,60 Z`, last }
})

// ---- 链路节点 ----
type StageState = 'pending' | 'active' | 'done' | 'skip' | 'warn' | 'error'
interface Stage {
  key: string
  label: string
  state: StageState
  sub?: string
  detail?: string
  ms?: number | null
}

const ragLabelMap: Record<string, string> = {
  off: 'RAG 未启用',
  no_hit: '未命中知识库',
  weak_hit: '弱命中',
  hit: '知识库命中',
  error: '检索失败',
}

const stages = computed<Stage[]>(() => {
  const m = props.msg
  if (!m) return []
  return m.mode === 'agent' ? agentStages(m) : chatStages(m)
})

function chatStages(m: NovaMsg): Stage[] {
  const t = m.timings
  const terminal = m.phase === 'error' || m.phase === 'cancelled'
  // 已推进到的阶段序号：0 准备 / 1 检索 / 2 生成 / 3 完成
  let reach = { preparing: 0, retrieving: 1, generating: 2, done: 3 }[m.phase] ?? 0
  if (terminal) reach = m.content || m.reasoning ? 2 : m.sources.length || m.scoreMode ? 1 : 0
  const metaKnown = reach >= 2 || !!m.scoreMode || m.sources.length > 0 || m.ragStatus !== 'off'
  const out: Stage[] = []

  out.push({ key: 'prep', label: '请求准备', state: reach === 0 && !terminal ? 'active' : 'done', sub: '加载 Prompt / 会话记忆', ms: t?.prepare_ms })

  if (!m.flags.clean) out.push({ key: 'clean', label: '输入清洗', state: 'skip', sub: '未开启' })
  else if (m.clean) {
    const c = m.clean
    out.push({
      key: 'clean',
      label: '输入清洗',
      state: c.fallback ? 'warn' : 'done',
      sub: `${c.mode} 通道 · ${c.changed ? '已改写' : '无需改写'}${c.fallback ? ` · 回退 ${c.fallback}` : ''}`,
      detail: c.clean_query,
      ms: c.ms,
    })
  } else out.push({ key: 'clean', label: '输入清洗', state: metaKnown ? 'done' : terminal ? 'pending' : 'active', sub: metaKnown ? '已完成' : '处理中' })

  if (!m.flags.rag) {
    out.push({ key: 'ret', label: '知识检索', state: 'skip', sub: '未启用 RAG' })
    out.push({ key: 'rr', label: '精排', state: 'skip', sub: '未启用 RAG' })
  } else {
    const retState: StageState =
      m.ragStatus === 'error' ? 'error' : reach >= 2 || (metaKnown && reach >= 1) ? 'done' : reach === 1 && !terminal ? 'active' : 'pending'
    out.push({
      key: 'ret',
      label: '知识检索',
      state: retState,
      sub: retState === 'done' || retState === 'error' ? `${ragLabelMap[m.ragStatus] ?? m.ragStatus} · ${m.sources.length} 片段` : retState === 'active' ? '向量 / 混合召回中' : '',
      ms: t?.retrieve_ms,
    })
    let rrState: StageState = 'pending'
    let rrSub = ''
    if (!m.flags.rerank) {
      rrState = 'skip'
      rrSub = '未开启 · 向量余弦打分'
    } else if (m.scoreMode === 'rerank') {
      rrState = 'done'
      rrSub = 'cross-encoder 重排序'
    } else if (metaKnown && (m.scoreMode || reach >= 2)) {
      rrState = 'warn'
      rrSub = m.rerankAvailable === false ? '服务端不可用 · 已回退余弦' : '未执行精排'
    } else if (reach === 1 && !terminal) {
      rrState = 'active'
      rrSub = '重排序中'
    }
    out.push({ key: 'rr', label: '精排', state: rrState, sub: rrSub, ms: t?.rerank_ms })
  }

  const genState: StageState =
    m.phase === 'error' && reach >= 2 ? 'error' : m.phase === 'cancelled' && reach >= 2 ? 'warn' : reach === 2 && !terminal ? 'active' : reach >= 3 ? 'done' : 'pending'
  out.push({
    key: 'gen',
    label: 'LLM 生成',
    state: genState,
    sub: reach >= 2 ? `${m.model}${m.reasoning ? ' · 含思考链' : ''}` : '',
    detail: genState === 'active' ? `已输出 ${m.charsOut} 字` : undefined,
    ms: t?.llm_ms,
  })
  out.push({
    key: 'end',
    label: '完成',
    state: m.phase === 'error' ? 'error' : m.phase === 'cancelled' ? 'warn' : reach >= 3 ? 'done' : 'pending',
    sub: m.phase === 'error' ? m.error : m.phase === 'cancelled' ? '用户已停止' : reach >= 3 ? `${m.tokens || '—'} tokens` : '',
    ms: reach >= 3 ? m.latency || t?.total_ms : null,
  })
  return out
}

function agentStages(m: NovaMsg): Stage[] {
  const out: Stage[] = []
  const started = m.steps.length > 0 || !!m.agentStep || m.phase === 'generating' || m.phase === 'done'
  out.push({ key: 'prep', label: '准备上下文', state: started || !m.streaming ? 'done' : 'active', sub: 'Prompt / 记忆 / 工具清单' })
  m.steps.forEach((st, i) => {
    out.push({
      key: `s${i}`,
      label: `${st.tool_name}`,
      state: stepState(st.status) as StageState,
      sub: `Step ${st.step} · ${st.status}`,
      detail: st.error || undefined,
      ms: st.latency_ms,
    })
  })
  const hasRunning = m.steps.some((s) => s.status === 'running')
  if (m.streaming && m.agentStep?.phase === 'thinking' && !hasRunning && m.phase !== 'generating') {
    out.push({ key: 'plan', label: '规划下一步', state: 'active', sub: `Step ${m.agentStep.step}/${m.agentStep.max} · 推理中` })
  }
  if (m.phase === 'awaiting') {
    out.push({ key: 'hitl', label: '人工审批', state: 'warn', sub: m.pending?.reason || '等待审批' })
  }
  const genState: StageState =
    m.phase === 'generating' && m.streaming ? 'active' : m.phase === 'done' && !m.streaming ? 'done' : m.phase === 'error' ? 'error' : 'pending'
  out.push({
    key: 'gen',
    label: '汇总生成',
    state: genState,
    sub: genState === 'active' ? `已输出 ${m.charsOut} 字` : m.model,
  })
  out.push({
    key: 'end',
    label: '完成',
    state: m.phase === 'error' ? 'error' : m.phase === 'cancelled' ? 'warn' : m.phase === 'done' && !m.streaming ? 'done' : 'pending',
    sub: m.phase === 'done' && !m.streaming ? `${m.steps.length} 次工具调用 · ${m.tokens || '—'} tokens` : m.phase === 'error' ? m.error : '',
    ms: m.phase === 'done' && !m.streaming ? m.latency : null,
  })
  return out
}

function stepState(status: string): string {
  if (status === 'ok' || status === 'approved') return 'done'
  if (status === 'running') return 'active'
  if (status === 'awaiting_approval') return 'warn'
  if (['error', 'validation_error', 'rejected', 'guardrail'].includes(status)) return 'error'
  return 'pending'
}
const maxStepMs = computed(() => Math.max(1, ...(props.msg?.steps.map((s) => s.latency_ms || 0) ?? [1])))
function stepPct(ms: number) {
  return ms ? Math.max(3, (ms / maxStepMs.value) * 100) : 0
}

// ---- 耗时瀑布 ----
const waterfall = computed(() => {
  const m = props.msg
  const empty = { segs: [] as { key: string; label: string; ms: number; pct: number; color: string }[], ttftPct: null as number | null, source: '' }
  if (!m || m.streaming) return empty
  const segs: { key: string; label: string; ms: number; color: string }[] = []
  let source = '服务端阶段计时'
  let ttft: number | null = null
  let total = 0
  if (m.mode === 'agent') {
    const toolMs = m.steps.reduce((s, x) => s + (x.latency_ms || 0), 0)
    total = m.latency || m.endedAt - m.startedAt
    if (toolMs) segs.push({ key: 'tool', label: '工具执行', ms: toolMs, color: 'linear-gradient(90deg,#f59e0b,#fbbf24)' })
    if (total - toolMs > 0) segs.push({ key: 'llm', label: 'LLM 推理', ms: total - toolMs, color: 'linear-gradient(90deg,#8b5cf6,#a78bfa)' })
    source = 'Agent 运行统计'
  } else if (m.timings) {
    const t = m.timings
    if (t.prepare_ms) segs.push({ key: 'prep', label: '准备', ms: t.prepare_ms, color: '#475569' })
    if (t.retrieve_ms) segs.push({ key: 'ret', label: '检索', ms: t.retrieve_ms, color: 'linear-gradient(90deg,#0891b2,#22d3ee)' })
    if (t.rerank_ms) segs.push({ key: 'rr', label: '精排', ms: t.rerank_ms, color: 'linear-gradient(90deg,#059669,#34d399)' })
    if (t.llm_ms) segs.push({ key: 'llm', label: '生成', ms: t.llm_ms, color: 'linear-gradient(90deg,#7c3aed,#a78bfa)' })
    total = t.total_ms || segs.reduce((s, x) => s + x.ms, 0)
    const rest = total - segs.reduce((s, x) => s + x.ms, 0)
    if (rest > total * 0.02) segs.push({ key: 'other', label: '其它', ms: rest, color: '#334155' })
    ttft = t.first_token_ms ?? m.serverTtft
  } else if (m.ttft && m.endedAt) {
    total = m.endedAt - m.startedAt
    segs.push({ key: 'wait', label: '首字等待', ms: m.ttft, color: 'linear-gradient(90deg,#0891b2,#22d3ee)' })
    segs.push({ key: 'gen', label: '流式输出', ms: total - m.ttft, color: 'linear-gradient(90deg,#7c3aed,#a78bfa)' })
    source = '客户端计时'
  }
  if (!segs.length || total <= 0) return empty
  const sum = segs.reduce((s, x) => s + x.ms, 0) || 1
  return {
    segs: segs.map((s) => ({ ...s, pct: (s.ms / sum) * 100 })),
    ttftPct: ttft && ttft < sum ? (ttft / sum) * 100 : null,
    source,
  }
})

// ---- 知识命中 ----
const threshold = computed(() => {
  const m = props.msg
  if (!m) return 0
  if (m.scoreMode === 'rerank') return props.thrRerank || 0
  if (m.scoreMode === 'cosine') return props.thrCosine || 0
  return 0
})
const scale = computed(() => {
  const scores = (props.msg?.sources ?? []).map((s) => s.score ?? 0)
  const max = Math.max(0, ...scores, threshold.value)
  return max <= 1 ? 1 : max * 1.05
})
function barPct(score?: number | null) {
  if (score == null) return 0
  return Math.max(2, Math.min(100, (score / scale.value) * 100))
}
const top1 = computed(() => props.msg?.sources[0]?.score ?? null)
const top1Text = computed(() => (top1.value == null ? '—' : top1.value.toFixed(2)))
const ringLen = computed(() => {
  const c = 2 * Math.PI * 26
  if (top1.value == null) return 0
  return (barPct(top1.value) / 100) * c
})
const passCount = computed(() =>
  threshold.value ? (props.msg?.sources ?? []).filter((s) => (s.score ?? 0) >= threshold.value).length : props.msg?.sources.length ?? 0,
)
const ragLabel = computed(() => ragLabelMap[props.msg?.ragStatus ?? 'off'] ?? '')
const ragDesc = computed(() => {
  const m = props.msg
  if (!m) return ''
  if (m.streaming && !m.sources.length && m.ragStatus === 'off') return '检索进行中…'
  return (
    {
      hit: '命中可靠知识片段，回答有据可依',
      weak_hit: 'top1 仅勉强过阈值，依据可能不足',
      no_hit: '无片段过阈值，回答不基于知识库',
      error: '向量检索失败，请检查向量服务',
      off: '本次未走知识库',
    }[m.ragStatus] ?? ''
  )
})
const scoreModeLabel = computed(() => {
  const s = props.msg?.scoreMode
  return s === 'rerank' ? 'cross-encoder 精排' : s === 'cosine' ? '向量余弦' : ''
})
</script>

<style scoped>
.ip {
  display: flex;
  flex-direction: column;
  min-height: 0;
  border-left: 1px solid var(--nv-border);
  background: rgba(8, 13, 26, 0.6);
}
.ip-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 16px;
  border-bottom: 1px solid var(--nv-border);
}
.ip-title { display: flex; align-items: center; gap: 7px; font-weight: 700; font-size: 13px; color: #bae6fd; letter-spacing: 0.5px; }
.ip-state { font-size: 10px; font-weight: 800; letter-spacing: 1.5px; padding: 3px 8px; border-radius: 5px; font-family: var(--nv-mono); }
.ip-state.live { color: #0b1220; background: var(--nv-cyan); animation: ipBlink 1.2s infinite; }
.ip-state.done { color: #6ee7b7; background: rgba(52, 211, 153, 0.12); }
.ip-state.wait { color: #451a03; background: var(--nv-amber); }
.ip-state.err { color: #fecaca; background: rgba(248, 113, 113, 0.2); }
.ip-state.cancel,
.ip-state.hist { color: #94a3b8; background: rgba(148, 163, 184, 0.12); }
@keyframes ipBlink { 50% { opacity: 0.55; } }

.ip-empty { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; color: var(--nv-text-mute); font-size: 12px; text-align: center; line-height: 1.8; padding: 20px; }
.ip-empty-radar { position: relative; width: 90px; height: 90px; margin-bottom: 16px; }
.ip-empty-radar i { position: absolute; inset: 0; border-radius: 50%; border: 1px solid rgba(56, 189, 248, 0.4); animation: ipRadar 3s ease-out infinite; }
.ip-empty-radar i:nth-child(2) { animation-delay: 1s; }
.ip-empty-radar i:nth-child(3) { animation-delay: 2s; }
@keyframes ipRadar { from { transform: scale(0.2); opacity: 1; } to { transform: scale(1); opacity: 0; } }

.ip-scroll { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 12px; }

.ip-metrics { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.ip-metric {
  padding: 10px 12px;
  border-radius: 10px;
  background: linear-gradient(160deg, rgba(30, 41, 59, 0.55), rgba(15, 23, 42, 0.55));
  border: 1px solid var(--nv-border);
  position: relative;
  overflow: hidden;
}
.ip-metric::after { content: ''; position: absolute; left: 0; top: 0; width: 2px; height: 100%; background: var(--nv-grad); opacity: 0.7; }
.ip-metric span { display: block; font-size: 10.5px; color: var(--nv-text-mute); letter-spacing: 0.5px; }
.ip-metric b { display: block; margin-top: 4px; font-family: var(--nv-mono); font-size: 19px; color: #f1f5f9; font-weight: 700; }
.ip-metric b small { font-size: 10px; color: var(--nv-text-mute); font-weight: 400; }
.ip-metric b.good { color: #6ee7b7; }
.ip-metric b.mid { color: #fcd34d; }
.ip-metric b.slow { color: #fca5a5; }
.ip-metric b.pending { color: #7dd3fc; }

.ip-card { padding: 12px; border-radius: 12px; background: var(--nv-panel); border: 1px solid var(--nv-border); }
.ip-card-h { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 10px; }
.ip-card-h span { font-size: 12px; font-weight: 700; color: #cbd5e1; letter-spacing: 0.5px; }
.ip-card-h em { font-style: normal; font-size: 10.5px; color: var(--nv-text-mute); font-family: var(--nv-mono); }
.ip-muted { font-size: 12px; color: var(--nv-text-mute); }

.ip-spark { width: 100%; height: 60px; display: block; }
.ip-grid { stroke: rgba(148, 163, 184, 0.08); stroke-dasharray: 3 4; }
.ip-spark-dot { fill: #a78bfa; filter: drop-shadow(0 0 4px #a78bfa); }
.ip-spark-empty { fill: #475569; font-size: 11px; }

/* 链路 */
.ip-flow { display: flex; flex-direction: column; }
.ip-node { display: flex; gap: 10px; min-height: 44px; }
.ip-node-rail { display: flex; flex-direction: column; align-items: center; width: 22px; flex-shrink: 0; }
.ip-node-dot {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 10px;
  font-weight: 700;
  font-family: var(--nv-mono);
  border: 1.5px solid #334155;
  color: #64748b;
  background: #0b1222;
  transition: all 0.3s;
  flex-shrink: 0;
}
.ip-node-line { flex: 1; width: 2px; min-height: 14px; margin: 3px 0; border-radius: 1px; background: #1e293b; position: relative; overflow: hidden; }
.ip-node-line.lit { background: linear-gradient(#22d3ee, #a78bfa); opacity: 0.6; }
.ip-node-line.flowing::after {
  content: '';
  position: absolute;
  left: 0;
  width: 100%;
  height: 50%;
  background: linear-gradient(transparent, #22d3ee, transparent);
  animation: ipFlowY 1s linear infinite;
}
@keyframes ipFlowY { from { top: -50%; } to { top: 100%; } }
.ip-node.done .ip-node-dot { border-color: #22d3ee; background: rgba(34, 211, 238, 0.15); color: #67e8f9; }
.ip-node.active .ip-node-dot { border-color: #22d3ee; color: #0b1220; background: #22d3ee; animation: ipNodePulse 1.3s infinite; }
@keyframes ipNodePulse {
  0% { box-shadow: 0 0 0 0 rgba(34, 211, 238, 0.7); }
  100% { box-shadow: 0 0 0 8px rgba(34, 211, 238, 0); }
}
.ip-node.warn .ip-node-dot { border-color: #fbbf24; color: #fbbf24; background: rgba(251, 191, 36, 0.12); }
.ip-node.error .ip-node-dot { border-color: #f87171; color: #f87171; background: rgba(248, 113, 113, 0.12); }
.ip-node.skip .ip-node-dot { border-style: dashed; opacity: 0.5; }
.ip-node.skip .ip-node-body { opacity: 0.45; }
.ip-node-body { flex: 1; min-width: 0; padding-bottom: 10px; }
.ip-node-top { display: flex; justify-content: space-between; align-items: center; min-height: 22px; }
.ip-node-label { font-size: 12.5px; font-weight: 600; color: #e2e8f0; font-family: inherit; }
.ip-node.active .ip-node-label { color: #67e8f9; }
.ip-node-ms { font-family: var(--nv-mono); font-size: 11px; color: #a5b4fc; padding: 1px 6px; border-radius: 4px; background: rgba(129, 140, 248, 0.1); }
.ip-node-sub { font-size: 11px; color: var(--nv-text-mute); margin-top: 1px; line-height: 1.5; word-break: break-all; }
.ip-node-detail { margin-top: 4px; font-size: 11px; color: #a5f3fc; background: rgba(34, 211, 238, 0.06); border-radius: 6px; padding: 4px 8px; word-break: break-all; }

/* 瀑布 */
.ip-wf-bar { position: relative; display: flex; height: 14px; border-radius: 7px; overflow: visible; background: #0b1222; }
.ip-wf-seg { height: 100%; min-width: 3px; transition: width 0.5s; }
.ip-wf-seg:first-child { border-radius: 7px 0 0 7px; }
.ip-wf-seg:last-child { border-radius: 0 7px 7px 0; }
.ip-wf-seg + .ip-wf-seg { box-shadow: -1px 0 0 #0b1222; }
.ip-wf-ttft { position: absolute; top: -5px; bottom: -5px; width: 2px; background: #fbbf24; box-shadow: 0 0 6px #fbbf24; }
.ip-wf-ttft span { position: absolute; top: -15px; left: 50%; transform: translateX(-50%); font-size: 9.5px; color: #fbbf24; white-space: nowrap; }
.ip-wf-legend { display: grid; grid-template-columns: 1fr 1fr; gap: 5px 10px; margin-top: 12px; }
.ip-wf-legend div { display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--nv-text-dim); }
.ip-wf-legend i { width: 8px; height: 8px; border-radius: 2px; flex-shrink: 0; }
.ip-wf-legend b { margin-left: auto; font-family: var(--nv-mono); font-weight: 600; color: #e2e8f0; }
.ip-wf-legend em { font-style: normal; font-family: var(--nv-mono); color: var(--nv-text-mute); width: 30px; text-align: right; }

/* 知识命中 */
.ip-rag-top { display: flex; gap: 12px; align-items: center; margin-bottom: 10px; }
.ip-ring { width: 64px; height: 64px; flex-shrink: 0; }
.ip-ring-bg { fill: none; stroke: #1e293b; stroke-width: 6; }
.ip-ring-fg { fill: none; stroke-width: 6; stroke-linecap: round; stroke: #64748b; transition: stroke-dasharray 0.8s ease-out; }
.ip-ring-fg.hit { stroke: #34d399; filter: drop-shadow(0 0 4px rgba(52, 211, 153, 0.6)); }
.ip-ring-fg.weak_hit { stroke: #fbbf24; }
.ip-ring-fg.no_hit { stroke: #fb923c; }
.ip-ring-fg.error { stroke: #f87171; }
.ip-ring-num { fill: #f1f5f9; font-size: 13px; font-weight: 700; font-family: var(--nv-mono); }
.ip-ring-cap { fill: #64748b; font-size: 7.5px; letter-spacing: 1px; }
.ip-rag-info { flex: 1; min-width: 0; }
.ip-rag-badge { display: inline-block; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 5px; }
.ip-rag-badge.hit { color: #6ee7b7; background: rgba(52, 211, 153, 0.12); }
.ip-rag-badge.weak_hit { color: #fcd34d; background: rgba(251, 191, 36, 0.12); }
.ip-rag-badge.no_hit { color: #fdba74; background: rgba(251, 146, 60, 0.12); }
.ip-rag-badge.error { color: #fca5a5; background: rgba(248, 113, 113, 0.12); }
.ip-rag-badge.off { color: #94a3b8; background: rgba(148, 163, 184, 0.1); }
.ip-rag-desc { font-size: 11px; color: var(--nv-text-dim); margin-top: 5px; line-height: 1.5; }
.ip-rag-thr { font-size: 10.5px; color: var(--nv-text-mute); margin-top: 3px; font-family: var(--nv-mono); }
.ip-rag-thr b { color: #fbbf24; }
.ip-src-list { display: flex; flex-direction: column; gap: 6px; }
.ip-src { padding: 8px 10px; border-radius: 9px; background: rgba(2, 6, 23, 0.45); border: 1px solid transparent; cursor: pointer; transition: all 0.2s; }
.ip-src:hover { border-color: rgba(56, 189, 248, 0.25); }
.ip-src.open { border-color: rgba(56, 189, 248, 0.35); background: rgba(14, 116, 144, 0.1); }
.ip-src.flash { animation: ipFlash 1.2s; }
@keyframes ipFlash { 0%, 50% { box-shadow: 0 0 0 2px #22d3ee, 0 0 20px rgba(34, 211, 238, 0.4); } }
.ip-src-top { display: flex; align-items: center; gap: 7px; }
.ip-src-idx { width: 16px; height: 16px; border-radius: 4px; background: rgba(34, 211, 238, 0.15); color: #67e8f9; font-size: 10px; font-weight: 700; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.ip-src-title { flex: 1; font-size: 12px; color: #e2e8f0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ip-src-score { font-family: var(--nv-mono); font-size: 11px; color: #a5f3fc; }
.ip-src-bar { position: relative; height: 5px; border-radius: 3px; background: #1e293b; margin-top: 7px; }
.ip-src-fill { height: 100%; border-radius: 3px; background: linear-gradient(90deg, #0891b2, #22d3ee, #a78bfa); transition: width 0.7s ease-out; }
.ip-src-fill.below { background: linear-gradient(90deg, #78350f, #f59e0b); }
.ip-src-thr { position: absolute; top: -3px; bottom: -3px; width: 2px; background: #fbbf24; border-radius: 1px; box-shadow: 0 0 4px #fbbf24; }
.ip-src-snip { margin-top: 8px; font-size: 11.5px; line-height: 1.65; color: var(--nv-text-dim); white-space: pre-wrap; word-break: break-word; max-height: 200px; overflow-y: auto; }
.ip-src-from { font-size: 10.5px; color: var(--nv-text-mute); margin-bottom: 4px; word-break: break-all; font-family: var(--nv-mono); }
.ip-src-from a { color: #67e8f9; }

/* Agent 步骤 */
.ip-steps { display: flex; flex-direction: column; gap: 6px; }
.ip-step { padding: 8px 10px; border-radius: 9px; background: rgba(2, 6, 23, 0.45); border-left: 3px solid #334155; cursor: pointer; }
.ip-step.done { border-left-color: #34d399; }
.ip-step.active { border-left-color: #22d3ee; }
.ip-step.warn { border-left-color: #fbbf24; }
.ip-step.error { border-left-color: #f87171; }
.ip-step-top { display: flex; align-items: center; gap: 7px; font-size: 11.5px; }
.ip-step-n { font-family: var(--nv-mono); font-size: 10px; color: var(--nv-text-mute); }
.ip-step-name { font-family: var(--nv-mono); color: #e2e8f0; font-weight: 600; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ip-step-st { font-size: 10px; color: var(--nv-text-mute); }
.ip-step-ms { font-family: var(--nv-mono); font-size: 10.5px; color: #a5b4fc; }
.ip-step-lat { height: 3px; border-radius: 2px; background: #1e293b; margin-top: 6px; overflow: hidden; }
.ip-step-lat div { height: 100%; background: linear-gradient(90deg, #f59e0b, #fbbf24); border-radius: 2px; transition: width 0.5s; }
.ip-step.active .ip-step-lat div { width: 40% !important; background: linear-gradient(90deg, transparent, #22d3ee, transparent); animation: ncFlowX 1s linear infinite; }
@keyframes ncFlowX { from { transform: translateX(-100%); } to { transform: translateX(250%); } }
.ip-step-detail { margin-top: 8px; display: flex; flex-direction: column; gap: 6px; }
.ip-step-detail b { display: block; font-size: 10px; color: var(--nv-text-mute); margin-bottom: 2px; }
.ip-step-detail code { display: block; font-family: var(--nv-mono); font-size: 10.5px; color: #cbd5e1; white-space: pre-wrap; word-break: break-all; background: rgba(2, 6, 23, 0.6); padding: 6px 8px; border-radius: 6px; max-height: 160px; overflow-y: auto; }
.ip-step-err { font-size: 11px; color: #fca5a5; }

.ip-kv { display: flex; justify-content: space-between; gap: 10px; font-size: 11.5px; padding: 4px 0; }
.ip-kv span { color: var(--nv-text-mute); flex-shrink: 0; }
.ip-kv b { color: #e2e8f0; font-weight: 500; text-align: right; font-family: var(--nv-mono); font-size: 11px; }
.ip-clean-q { margin-top: 4px; font-size: 11px; color: #a5f3fc; background: rgba(34, 211, 238, 0.06); padding: 6px 8px; border-radius: 6px; line-height: 1.6; white-space: pre-wrap; max-height: 120px; overflow-y: auto; }
</style>
