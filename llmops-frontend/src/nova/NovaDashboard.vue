<template>
  <div class="nd">
    <div class="nd-head">
      <div>
        <h1>运维可视化看板</h1>
        <p>基于最近 {{ logs.length }} 次对话调用 · {{ runs.length }} 次 Agent 运行实时统计</p>
      </div>
      <button class="nd-refresh" :class="{ spin: loading }" @click="load">
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M21 12a9 9 0 1 1-2.6-6.4M21 3v6h-6" /></svg>
        刷新
      </button>
    </div>

    <!-- KPI -->
    <div class="nd-kpis">
      <div v-for="k in kpis" :key="k.label" class="nd-kpi" :style="{ '--c': k.color }">
        <span>{{ k.label }}</span>
        <b>{{ k.value }}<small v-if="k.unit">{{ k.unit }}</small></b>
        <em>{{ k.sub }}</em>
        <svg class="nd-kpi-spark" viewBox="0 0 100 28" preserveAspectRatio="none">
          <polyline :points="k.spark" fill="none" :stroke="k.color" stroke-width="1.6" />
        </svg>
      </div>
    </div>

    <div class="nd-grid">
      <!-- 延迟趋势 -->
      <div class="nd-card wide">
        <div class="nd-card-h">
          <span>端到端延迟趋势</span>
          <em><i class="lg c1" />延迟 <i class="lg c2" />首字 <i class="lg c3" />P95</em>
        </div>
        <svg class="nd-line" viewBox="0 0 640 200" preserveAspectRatio="none" @mouseleave="hover = -1">
          <defs>
            <linearGradient id="ndArea" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stop-color="#22d3ee" stop-opacity="0.35" />
              <stop offset="1" stop-color="#22d3ee" stop-opacity="0" />
            </linearGradient>
          </defs>
          <g v-for="g in trend.grid" :key="g.y">
            <line x1="40" x2="636" :y1="g.y" :y2="g.y" class="nd-gridline" />
            <text x="34" :y="g.y + 3" text-anchor="end" class="nd-axis">{{ g.label }}</text>
          </g>
          <path v-if="trend.area" :d="trend.area" fill="url(#ndArea)" />
          <path v-if="trend.line" :d="trend.line" fill="none" stroke="#22d3ee" stroke-width="1.8" />
          <path v-if="trend.ttft" :d="trend.ttft" fill="none" stroke="#a78bfa" stroke-width="1.4" stroke-dasharray="1 0" opacity="0.85" />
          <line v-if="trend.p95y != null" x1="40" x2="636" :y1="trend.p95y" :y2="trend.p95y" class="nd-p95" />
          <circle v-for="(p, i) in trend.fails" :key="'f' + i" :cx="p[0]" :cy="p[1]" r="3.5" class="nd-fail" />
          <rect
            v-for="(p, i) in trend.pts"
            :key="'h' + i"
            :x="p[0] - trend.step / 2"
            y="0"
            :width="trend.step"
            height="190"
            fill="transparent"
            @mouseenter="hover = i"
          />
          <template v-if="hover >= 0 && trend.pts[hover]">
            <line :x1="trend.pts[hover]![0]" :x2="trend.pts[hover]![0]" y1="8" y2="180" class="nd-cross" />
            <circle :cx="trend.pts[hover]![0]" :cy="trend.pts[hover]![1]" r="4" class="nd-dot" />
          </template>
          <text v-if="!trend.line" x="320" y="100" text-anchor="middle" class="nd-axis">暂无调用数据</text>
        </svg>
        <div v-if="hover >= 0 && hoverRow" class="nd-tip">
          <b>#{{ hoverRow.id }}</b> {{ hoverRow.model_name }} · {{ hoverRow.latency_ms }}ms · {{ hoverRow.total_tokens }} tokens
          <span>{{ hoverRow.user_input.slice(0, 60) }}</span>
        </div>
      </div>

      <!-- 状态环 -->
      <div class="nd-card">
        <div class="nd-card-h"><span>调用成功率</span></div>
        <div class="nd-donut-wrap">
          <svg viewBox="0 0 120 120" class="nd-donut">
            <circle cx="60" cy="60" r="46" class="nd-donut-bg" />
            <circle
              v-for="s in statusArcs"
              :key="s.label"
              cx="60"
              cy="60"
              r="46"
              fill="none"
              :stroke="s.color"
              stroke-width="12"
              :stroke-dasharray="`${s.len} 999`"
              :stroke-dashoffset="-s.offset"
              transform="rotate(-90 60 60)"
              class="nd-arc"
            />
            <text x="60" y="58" text-anchor="middle" class="nd-donut-num">{{ successRate }}</text>
            <text x="60" y="74" text-anchor="middle" class="nd-donut-cap">SUCCESS</text>
          </svg>
          <div class="nd-legend">
            <div v-for="s in statusArcs" :key="s.label"><i :style="{ background: s.color }" />{{ s.label }}<b>{{ s.count }}</b></div>
          </div>
        </div>
      </div>

      <!-- 阶段占比 -->
      <div class="nd-card">
        <div class="nd-card-h"><span>平均阶段耗时</span><em>{{ phaseAvg.n }} 条含计时</em></div>
        <div class="nd-phase">
          <div v-for="p in phaseAvg.items" :key="p.label" class="nd-phase-row">
            <span>{{ p.label }}</span>
            <div class="nd-phase-bar"><div :style="{ width: p.pct + '%', background: p.color }" /></div>
            <b>{{ fmtMs(p.ms) }}</b>
          </div>
          <div v-if="!phaseAvg.n" class="nd-empty">暂无阶段计时数据</div>
        </div>
      </div>

      <!-- 模型分布 -->
      <div class="nd-card">
        <div class="nd-card-h"><span>模型调用分布</span></div>
        <div class="nd-bars">
          <div v-for="m in modelDist" :key="m.name" class="nd-bar-row">
            <span :title="m.name">{{ m.name }}</span>
            <div class="nd-bar"><div :style="{ width: m.pct + '%' }" /></div>
            <b>{{ m.count }}</b>
            <em>{{ fmtMs(m.avg) }}</em>
          </div>
          <div v-if="!modelDist.length" class="nd-empty">暂无数据</div>
        </div>
      </div>

      <!-- 24h 热力 -->
      <div class="nd-card">
        <div class="nd-card-h"><span>时段活跃热力</span><em>按小时聚合</em></div>
        <div class="nd-heat">
          <div
            v-for="(h, i) in heat"
            :key="i"
            class="nd-heat-cell"
            :style="{ background: heatColor(h) }"
            :title="`${i}:00 · ${h} 次`"
          >
            <span v-if="i % 6 === 0">{{ i }}</span>
          </div>
        </div>
        <div class="nd-heat-scale"><span>少</span><i v-for="n in 5" :key="n" :style="{ background: heatColor((n / 5) * heatMax) }" /><span>多</span></div>
      </div>

      <!-- Agent 工具使用 -->
      <div class="nd-card">
        <div class="nd-card-h"><span>Agent 工具调用频次</span><em>{{ runs.length }} runs</em></div>
        <div class="nd-bars">
          <div v-for="t in toolDist" :key="t.name" class="nd-bar-row">
            <span :title="t.name">{{ t.name }}</span>
            <div class="nd-bar violet"><div :style="{ width: t.pct + '%' }" /></div>
            <b>{{ t.count }}</b>
          </div>
          <div v-if="!toolDist.length" class="nd-empty">暂无 Agent 运行</div>
        </div>
        <div v-if="runStatus.length" class="nd-runst">
          <span v-for="s in runStatus" :key="s.k" :class="s.k">{{ s.k }} <b>{{ s.n }}</b></span>
        </div>
      </div>

      <!-- 最近调用 -->
      <div class="nd-card wide">
        <div class="nd-card-h"><span>最近调用</span><em>点击「运行日志」查看完整记录</em></div>
        <div class="nd-recent">
          <div v-for="r in logs.slice(0, 8)" :key="r.id" class="nd-rec">
            <i :class="r.status === 'success' ? 'ok' : 'bad'" />
            <span class="nd-rec-q">{{ r.user_input }}</span>
            <span class="nd-rec-m">{{ r.model_name }}</span>
            <div class="nd-rec-bar"><div :style="{ width: Math.min(100, (r.latency_ms / (latMax || 1)) * 100) + '%' }" /></div>
            <span class="nd-rec-ms">{{ fmtMs(r.latency_ms) }}</span>
            <span class="nd-rec-t">{{ String(r.created_at).replace('T', ' ').slice(5, 16) }}</span>
          </div>
          <div v-if="!logs.length" class="nd-empty">暂无调用记录</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { listLogs } from '../api/logs'
import { listAgentRuns } from '../api/agent'
import type { AgentRunSummary, ChatLog } from '../types'
import { fmtMs } from './novaTypes'

const logs = ref<ChatLog[]>([])
const runs = ref<AgentRunSummary[]>([])
const total = ref(0)
const loading = ref(false)
const hover = ref(-1)

async function load() {
  loading.value = true
  try {
    const [l, r] = await Promise.allSettled([listLogs({ page: 1, page_size: 200 }), listAgentRuns({ page: 1, page_size: 100 })])
    if (l.status === 'fulfilled') {
      logs.value = l.value.items
      total.value = l.value.total
    }
    if (r.status === 'fulfilled') runs.value = r.value.items
  } finally {
    loading.value = false
  }
}
onMounted(load)

function pct(arr: number[], p: number) {
  if (!arr.length) return 0
  const s = [...arr].sort((a, b) => a - b)
  return s[Math.min(s.length - 1, Math.floor((p / 100) * s.length))] ?? 0
}
function sparkPts(vals: number[]) {
  if (vals.length < 2) return '0,26 100,26'
  const max = Math.max(...vals, 1)
  return vals.map((v, i) => `${((i / (vals.length - 1)) * 100).toFixed(1)},${(26 - (v / max) * 22).toFixed(1)}`).join(' ')
}

const chrono = computed(() => [...logs.value].reverse())
const lats = computed(() => logs.value.map((r) => r.latency_ms || 0))
const latMax = computed(() => Math.max(0, ...lats.value))
const okCount = computed(() => logs.value.filter((r) => r.status === 'success').length)
const successRate = computed(() => (logs.value.length ? `${((okCount.value / logs.value.length) * 100).toFixed(1)}%` : '—'))

const kpis = computed(() => {
  const c = chrono.value
  const avg = lats.value.length ? lats.value.reduce((a, b) => a + b, 0) / lats.value.length : 0
  const tok = logs.value.length ? logs.value.reduce((a, r) => a + (r.total_tokens || 0), 0) / logs.value.length : 0
  const ttfts = logs.value.map((r) => r.timings?.first_token_ms || 0).filter((x) => x > 0)
  const ttftAvg = ttfts.length ? ttfts.reduce((a, b) => a + b, 0) / ttfts.length : 0
  const tail = c.slice(-40)
  return [
    { label: '累计调用', value: total.value, unit: '', sub: `采样 ${logs.value.length} 条`, color: '#22d3ee', spark: sparkPts(tail.map(() => 1).map((_v, i) => i)) },
    { label: '成功率', value: successRate.value, unit: '', sub: `失败 ${logs.value.length - okCount.value} 次`, color: '#34d399', spark: sparkPts(tail.map((r) => (r.status === 'success' ? 1 : 0.2))) },
    { label: '平均延迟', value: fmtMs(avg), unit: '', sub: `P95 ${fmtMs(pct(lats.value, 95))}`, color: '#38bdf8', spark: sparkPts(tail.map((r) => r.latency_ms)) },
    { label: '平均首字', value: fmtMs(ttftAvg), unit: '', sub: `${ttfts.length} 条流式记录`, color: '#a78bfa', spark: sparkPts(tail.map((r) => r.timings?.first_token_ms || 0)) },
    { label: '平均 Tokens', value: Math.round(tok), unit: '', sub: '每次调用', color: '#fbbf24', spark: sparkPts(tail.map((r) => r.total_tokens)) },
    { label: 'Agent 运行', value: runs.value.length, unit: '', sub: `平均 ${runs.value.length ? (runs.value.reduce((a, r) => a + r.step_count, 0) / runs.value.length).toFixed(1) : 0} 步`, color: '#f472b6', spark: sparkPts([...runs.value].reverse().map((r) => r.latency_ms)) },
  ]
})

// 延迟趋势（最近 80 条）
const trendRows = computed(() => chrono.value.slice(-80))
const trend = computed(() => {
  const rows = trendRows.value
  const empty = { line: '', area: '', ttft: '', pts: [] as [number, number][], fails: [] as [number, number][], grid: [] as { y: number; label: string }[], p95y: null as number | null, step: 0 }
  if (rows.length < 2) return empty
  const max = Math.max(...rows.map((r) => r.latency_ms), 1) * 1.1
  const x0 = 40
  const w = 596
  const y = (v: number) => 180 - (v / max) * 170
  const step = w / (rows.length - 1)
  const pts = rows.map((r, i) => [x0 + i * step, y(r.latency_ms)] as [number, number])
  const line = pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ')
  const tt = rows.map((r, i) => (r.timings?.first_token_ms ? [x0 + i * step, y(r.timings.first_token_ms)] : null))
  let ttft = ''
  tt.forEach((p) => {
    if (p) ttft += `${ttft ? 'L' : 'M'}${p[0]!.toFixed(1)},${p[1]!.toFixed(1)} `
  })
  const grid = [0, 0.25, 0.5, 0.75, 1].map((f) => ({ y: y(max * f), label: fmtMs(max * f).replace('—', '0') }))
  const fails = rows.map((r, i) => (r.status !== 'success' ? pts[i] : null)).filter((p): p is [number, number] => !!p)
  return {
    line,
    area: `${line} L${pts[pts.length - 1]![0].toFixed(1)},180 L${x0},180 Z`,
    ttft,
    pts,
    fails,
    grid,
    p95y: y(pct(rows.map((r) => r.latency_ms), 95)),
    step,
  }
})
const hoverRow = computed(() => trendRows.value[hover.value])

const statusArcs = computed(() => {
  const c = 2 * Math.PI * 46
  const n = logs.value.length || 1
  const groups: Record<string, number> = {}
  logs.value.forEach((r) => (groups[r.status] = (groups[r.status] ?? 0) + 1))
  const colors: Record<string, string> = { success: '#34d399', failed: '#f87171' }
  let off = 0
  return Object.entries(groups).map(([k, v]) => {
    const len = (v / n) * c
    const arc = { label: k, count: v, len: Math.max(0, len - 2), offset: off, color: colors[k] ?? '#fbbf24' }
    off += len
    return arc
  })
})

const phaseAvg = computed(() => {
  const rows = logs.value.filter((r) => r.timings)
  const n = rows.length
  const avg = (f: (r: ChatLog) => number | undefined | null) => (n ? rows.reduce((a, r) => a + (f(r) || 0), 0) / n : 0)
  const items = [
    { label: '准备', ms: avg((r) => r.timings?.prepare_ms), color: '#64748b' },
    { label: '检索', ms: avg((r) => r.timings?.retrieve_ms), color: 'linear-gradient(90deg,#0891b2,#22d3ee)' },
    { label: '精排', ms: avg((r) => r.timings?.rerank_ms), color: 'linear-gradient(90deg,#059669,#34d399)' },
    { label: '首字', ms: avg((r) => r.timings?.first_token_ms), color: 'linear-gradient(90deg,#d97706,#fbbf24)' },
    { label: '生成', ms: avg((r) => r.timings?.llm_ms), color: 'linear-gradient(90deg,#7c3aed,#a78bfa)' },
  ]
  const max = Math.max(1, ...items.map((i) => i.ms))
  return { n, items: items.map((i) => ({ ...i, pct: (i.ms / max) * 100 })) }
})

const modelDist = computed(() => {
  const m: Record<string, { count: number; lat: number }> = {}
  logs.value.forEach((r) => {
    const k = r.model_name || r.model_provider || 'unknown'
    m[k] = m[k] ?? { count: 0, lat: 0 }
    m[k]!.count++
    m[k]!.lat += r.latency_ms || 0
  })
  const arr = Object.entries(m).map(([name, v]) => ({ name, count: v.count, avg: v.lat / v.count }))
  const max = Math.max(1, ...arr.map((a) => a.count))
  return arr.sort((a, b) => b.count - a.count).slice(0, 6).map((a) => ({ ...a, pct: (a.count / max) * 100 }))
})

const heat = computed(() => {
  const h = new Array<number>(24).fill(0)
  logs.value.forEach((r) => {
    const d = new Date(r.created_at)
    if (!isNaN(d.getTime())) h[d.getHours()] = (h[d.getHours()] ?? 0) + 1
  })
  return h
})
const heatMax = computed(() => Math.max(1, ...heat.value))
function heatColor(v: number) {
  if (!v) return 'rgba(30,41,59,0.6)'
  const a = 0.15 + (v / heatMax.value) * 0.85
  return `rgba(34,211,238,${a.toFixed(2)})`
}

const toolDist = computed(() => {
  const m: Record<string, number> = {}
  runs.value.forEach((r) => r.tools_used?.forEach((t) => (m[t] = (m[t] ?? 0) + 1)))
  const arr = Object.entries(m).map(([name, count]) => ({ name, count }))
  const max = Math.max(1, ...arr.map((a) => a.count))
  return arr.sort((a, b) => b.count - a.count).slice(0, 7).map((a) => ({ ...a, pct: (a.count / max) * 100 }))
})
const runStatus = computed(() => {
  const m: Record<string, number> = {}
  runs.value.forEach((r) => (m[r.status] = (m[r.status] ?? 0) + 1))
  return Object.entries(m).map(([k, n]) => ({ k, n }))
})
</script>

<style scoped>
.nd { max-width: 1400px; margin: 0 auto; color: var(--nv-text); }
.nd-head { display: flex; justify-content: space-between; align-items: flex-end; margin-bottom: 18px; }
.nd-head h1 {
  margin: 0;
  font-size: 22px;
  background: linear-gradient(90deg, #e0f2fe, #c4b5fd);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.nd-head p { margin: 6px 0 0; font-size: 12px; color: var(--nv-text-mute); }
.nd-refresh {
  display: flex; align-items: center; gap: 6px; height: 32px; padding: 0 14px; border-radius: 9px;
  border: 1px solid var(--nv-border-hi); background: rgba(34, 211, 238, 0.08); color: #a5f3fc; cursor: pointer; font-size: 12px;
}
.nd-refresh.spin svg { animation: ndSpin 0.8s linear infinite; }
@keyframes ndSpin { to { transform: rotate(360deg); } }

.nd-kpis { display: grid; grid-template-columns: repeat(6, 1fr); gap: 12px; margin-bottom: 14px; }
.nd-kpi {
  position: relative; overflow: hidden; padding: 14px 14px 10px; border-radius: 12px;
  background: var(--nv-panel); border: 1px solid var(--nv-border);
}
.nd-kpi::before { content: ''; position: absolute; top: 0; left: 0; right: 0; height: 2px; background: var(--c); box-shadow: 0 0 12px var(--c); }
.nd-kpi span { font-size: 11px; color: var(--nv-text-mute); letter-spacing: 0.5px; }
.nd-kpi b { display: block; font-family: var(--nv-mono); font-size: 24px; margin-top: 6px; color: #f8fafc; }
.nd-kpi em { font-style: normal; font-size: 11px; color: var(--nv-text-dim); }
.nd-kpi-spark { width: 100%; height: 28px; margin-top: 6px; opacity: 0.8; }

.nd-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
.nd-card { position: relative; padding: 14px 16px; border-radius: 14px; background: var(--nv-panel); border: 1px solid var(--nv-border); min-width: 0; }
.nd-card.wide { grid-column: span 2; }
.nd-card-h { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 12px; }
.nd-card-h span { font-size: 13px; font-weight: 700; color: #cbd5e1; }
.nd-card-h em { font-style: normal; font-size: 11px; color: var(--nv-text-mute); display: flex; align-items: center; gap: 5px; }
.lg { display: inline-block; width: 10px; height: 3px; border-radius: 2px; margin-left: 6px; }
.lg.c1 { background: #22d3ee; } .lg.c2 { background: #a78bfa; } .lg.c3 { background: #fbbf24; }
.nd-line { width: 100%; height: 220px; display: block; }
.nd-gridline { stroke: rgba(148, 163, 184, 0.08); stroke-dasharray: 3 4; }
.nd-axis { fill: #64748b; font-size: 9px; font-family: var(--nv-mono); }
.nd-p95 { stroke: #fbbf24; stroke-dasharray: 5 4; opacity: 0.7; }
.nd-fail { fill: #f87171; filter: drop-shadow(0 0 4px #f87171); }
.nd-cross { stroke: rgba(148, 163, 184, 0.4); stroke-dasharray: 2 3; }
.nd-dot { fill: #0b1222; stroke: #22d3ee; stroke-width: 2; }
.nd-tip {
  position: absolute; top: 44px; right: 18px; max-width: 60%; padding: 8px 10px; border-radius: 8px;
  background: rgba(2, 6, 23, 0.92); border: 1px solid var(--nv-border-hi); font-size: 11px; font-family: var(--nv-mono); color: #e2e8f0;
}
.nd-tip span { display: block; color: var(--nv-text-mute); margin-top: 3px; font-family: inherit; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.nd-donut-wrap { display: flex; align-items: center; gap: 16px; }
.nd-donut { width: 150px; height: 150px; flex-shrink: 0; }
.nd-donut-bg { fill: none; stroke: #1e293b; stroke-width: 12; }
.nd-arc { transition: stroke-dasharray 0.8s; }
.nd-donut-num { fill: #f8fafc; font-size: 17px; font-weight: 700; font-family: var(--nv-mono); }
.nd-donut-cap { fill: #64748b; font-size: 8px; letter-spacing: 1.5px; }
.nd-legend { display: flex; flex-direction: column; gap: 8px; flex: 1; }
.nd-legend div { display: flex; align-items: center; gap: 7px; font-size: 12px; color: var(--nv-text-dim); }
.nd-legend i { width: 9px; height: 9px; border-radius: 3px; }
.nd-legend b { margin-left: auto; font-family: var(--nv-mono); color: #f1f5f9; }

.nd-phase { display: flex; flex-direction: column; gap: 11px; }
.nd-phase-row { display: grid; grid-template-columns: 36px 1fr 60px; align-items: center; gap: 10px; font-size: 12px; color: var(--nv-text-dim); }
.nd-phase-bar { height: 8px; border-radius: 4px; background: #1e293b; overflow: hidden; }
.nd-phase-bar div { height: 100%; border-radius: 4px; transition: width 0.8s; }
.nd-phase-row b { font-family: var(--nv-mono); font-size: 11.5px; text-align: right; color: #e2e8f0; }

.nd-bars { display: flex; flex-direction: column; gap: 9px; }
.nd-bar-row { display: grid; grid-template-columns: 110px 1fr 34px auto; align-items: center; gap: 8px; font-size: 12px; }
.nd-bar-row span { color: var(--nv-text-dim); font-family: var(--nv-mono); font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.nd-bar { height: 8px; border-radius: 4px; background: #1e293b; overflow: hidden; }
.nd-bar div { height: 100%; border-radius: 4px; background: linear-gradient(90deg, #0891b2, #22d3ee); transition: width 0.8s; }
.nd-bar.violet div { background: linear-gradient(90deg, #7c3aed, #f472b6); }
.nd-bar-row b { font-family: var(--nv-mono); text-align: right; color: #f1f5f9; }
.nd-bar-row em { font-style: normal; font-family: var(--nv-mono); font-size: 10.5px; color: var(--nv-text-mute); }

.nd-heat { display: grid; grid-template-columns: repeat(12, 1fr); gap: 4px; }
.nd-heat-cell { position: relative; aspect-ratio: 1; border-radius: 4px; transition: transform 0.15s; }
.nd-heat-cell:hover { transform: scale(1.15); outline: 1px solid #67e8f9; }
.nd-heat-cell span { position: absolute; left: 3px; top: 1px; font-size: 8.5px; color: rgba(226, 232, 240, 0.6); font-family: var(--nv-mono); }
.nd-heat-scale { display: flex; align-items: center; justify-content: flex-end; gap: 3px; margin-top: 10px; font-size: 10px; color: var(--nv-text-mute); }
.nd-heat-scale i { width: 12px; height: 8px; border-radius: 2px; }

.nd-runst { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; padding-top: 10px; border-top: 1px dashed var(--nv-border); }
.nd-runst span { font-size: 10.5px; font-family: var(--nv-mono); padding: 2px 8px; border-radius: 5px; background: rgba(148, 163, 184, 0.1); color: var(--nv-text-dim); }
.nd-runst .completed { color: #6ee7b7; background: rgba(52, 211, 153, 0.1); }
.nd-runst .failed, .nd-runst .rejected { color: #fca5a5; background: rgba(248, 113, 113, 0.1); }
.nd-runst .awaiting_approval { color: #fcd34d; background: rgba(251, 191, 36, 0.1); }

.nd-recent { display: flex; flex-direction: column; }
.nd-rec { display: grid; grid-template-columns: 10px 1fr 120px 140px 60px 84px; align-items: center; gap: 10px; padding: 8px 4px; border-bottom: 1px solid rgba(148, 163, 184, 0.07); font-size: 12px; }
.nd-rec:last-child { border-bottom: none; }
.nd-rec i { width: 7px; height: 7px; border-radius: 50%; }
.nd-rec i.ok { background: #34d399; box-shadow: 0 0 6px #34d399; }
.nd-rec i.bad { background: #f87171; box-shadow: 0 0 6px #f87171; }
.nd-rec-q { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: #e2e8f0; }
.nd-rec-m, .nd-rec-t { font-family: var(--nv-mono); font-size: 11px; color: var(--nv-text-mute); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.nd-rec-bar { height: 5px; border-radius: 3px; background: #1e293b; overflow: hidden; }
.nd-rec-bar div { height: 100%; background: linear-gradient(90deg, #22d3ee, #a78bfa); }
.nd-rec-ms { font-family: var(--nv-mono); font-size: 11px; text-align: right; color: #a5b4fc; }
.nd-empty { font-size: 12px; color: var(--nv-text-mute); text-align: center; padding: 16px 0; }

@media (max-width: 1200px) {
  .nd-kpis { grid-template-columns: repeat(3, 1fr); }
  .nd-grid { grid-template-columns: 1fr 1fr; }
}
</style>
