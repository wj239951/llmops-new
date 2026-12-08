<template>
  <div>
    <h1>运行日志与轨迹观测</h1>
    <div class="card">
      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <!-- Tab 1：原有对话调用日志（完全保留） -->
        <el-tab-pane label="对话调用日志" name="chat">
          <div class="toolbar">
            <el-select v-model="status" placeholder="状态筛选" clearable style="width: 140px" @change="onFilterChange">
              <el-option label="全部" value="" />
              <el-option label="成功" value="success" />
              <el-option label="失败" value="failed" />
            </el-select>
            <el-button style="margin-left: 8px" @click="load">刷新</el-button>
          </div>
          <el-table :data="rows" style="margin-top: 12px">
            <el-table-column prop="id" label="ID" width="70" />
            <el-table-column prop="model_provider" label="模型商" width="110" />
            <el-table-column prop="model_name" label="模型" width="150" />
            <el-table-column prop="user_input" label="用户输入" />
            <!-- 阶段耗时瀑布条：检索 / 精排 / 生成 各占一段，鼠标悬停看具体毫秒 -->
            <el-table-column label="阶段耗时" width="300">
              <template #default="{ row }">
                <div v-if="row.timings" class="phase-wrap" :title="timingText(row)">
                  <div class="phase-bar">
                    <span
                      v-for="p in phaseSegments(row)"
                      :key="p.key"
                      class="phase-seg"
                      :style="{ width: p.width + '%', background: p.color }"
                    />
                  </div>
                  <span class="phase-total">{{ row.latency_ms }} ms</span>
                </div>
                <span v-else class="muted">—</span>
              </template>
            </el-table-column>
            <el-table-column prop="total_tokens" label="Tokens" width="90" />
            <el-table-column prop="status" label="状态" width="90" />
            <el-table-column prop="created_at" label="时间" width="180" />
          </el-table>
          <el-pagination
            style="margin-top: 12px; justify-content: flex-end"
            layout="total, prev, pager, next"
            :total="total"
            :page-size="pageSize"
            v-model:current-page="page"
            @current-change="load"
          />
        </el-tab-pane>

        <!-- Tab 2：Agent 轨迹追踪 -->
        <el-tab-pane label="Agent 轨迹追踪" name="agent">
          <div class="toolbar">
            <el-select
              v-model="agentStatus"
              placeholder="运行状态"
              clearable
              style="width: 160px"
              @change="onAgentFilterChange"
            >
              <el-option label="全部" value="" />
              <el-option label="已完成 (completed)" value="completed" />
              <el-option label="待审批 (awaiting_approval)" value="awaiting_approval" />
              <el-option label="已拒绝 (rejected)" value="rejected" />
              <el-option label="失败 (failed)" value="failed" />
            </el-select>
            <el-button style="margin-left: 8px" @click="loadAgentRuns">刷新</el-button>
          </div>
          <el-table :data="agentRuns" style="margin-top: 12px">
            <el-table-column label="Run ID" width="120">
              <template #default="{ row }">
                <code>{{ row.run_id.slice(0, 8) }}</code>
              </template>
            </el-table-column>
            <el-table-column label="模型" width="180">
              <template #default="{ row }">
                {{ row.model_provider ? `${row.model_provider} / ${row.model_name}` : '—' }}
              </template>
            </el-table-column>
            <el-table-column prop="user_query" label="任务输入" min-width="200" show-overflow-tooltip />
            <el-table-column label="调用工具" min-width="220">
              <template #default="{ row }">
                <el-tag
                  v-for="t in row.tools_used"
                  :key="t"
                  size="small"
                  type="info"
                  style="margin-right: 4px; margin-bottom: 2px"
                >
                  {{ t }}
                </el-tag>
                <span v-if="!row.tools_used?.length" class="muted">无工具调用</span>
              </template>
            </el-table-column>
            <el-table-column label="Span / 耗时" width="140">
              <template #default="{ row }">
                {{ row.span_count }} spans · {{ row.latency_ms }} ms
              </template>
            </el-table-column>
            <el-table-column prop="total_tokens" label="Tokens" width="90" />
            <el-table-column label="状态" width="130">
              <template #default="{ row }">
                <el-tag size="small" :type="runStatusTagType(row.status)">{{ row.status }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="110" fixed="right">
              <template #default="{ row }">
                <el-button type="primary" link size="small" @click="openTraceDrawer(row)">
                  查看瀑布流
                </el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-pagination
            style="margin-top: 12px; justify-content: flex-end"
            layout="total, prev, pager, next"
            :total="agentTotal"
            :page-size="agentPageSize"
            v-model:current-page="agentPage"
            @current-change="loadAgentRuns"
          />
        </el-tab-pane>

        <!-- Tab 3：检修工单台账 -->
        <el-tab-pane label="检修工单台账" name="workorders">
          <div class="toolbar">
            <el-input
              v-model="woEquipmentFilter"
              placeholder="按设备编号筛选（如 ZX-1200）"
              clearable
              style="width: 240px"
              @keyup.enter="loadWorkOrders"
              @clear="loadWorkOrders"
            />
            <el-button style="margin-left: 8px" @click="loadWorkOrders">查询 / 刷新</el-button>
          </div>
          <el-table :data="workOrders" style="margin-top: 12px">
            <el-table-column prop="order_no" label="工单编号" width="190" />
            <el-table-column prop="equipment_code" label="设备编号" width="110" />
            <el-table-column prop="fault_code" label="故障码" width="90">
              <template #default="{ row }">{{ row.fault_code || '—' }}</template>
            </el-table-column>
            <el-table-column prop="title" label="工单标题" min-width="180" />
            <el-table-column label="优先级" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="priorityTagType(row.priority)">{{ row.priority }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="woStatusTagType(row.status)">{{ row.status }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="approved_by" label="审批人" width="100">
              <template #default="{ row }">{{ row.approved_by || '—' }}</template>
            </el-table-column>
            <el-table-column label="操作" width="170" fixed="right">
              <template #default="{ row }">
                <el-button
                  v-if="row.status === 'open'"
                  type="primary"
                  link
                  size="small"
                  @click="changeOrderStatus(row, 'in_progress')"
                >
                  开始处理
                </el-button>
                <el-button
                  v-if="row.status === 'open' || row.status === 'in_progress'"
                  type="success"
                  link
                  size="small"
                  @click="changeOrderStatus(row, 'completed')"
                >
                  标记完成
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <!-- Trace 瀑布流抽屉 -->
    <el-drawer
      v-model="traceDrawerVisible"
      :title="`Agent 执行轨迹瀑布流（run=${selectedRun?.run_id.slice(0, 8) || ''}）`"
      size="55%"
    >
      <div v-if="selectedRun" class="trace-summary">
        <div><strong>任务：</strong>{{ selectedRun.user_query }}</div>
        <div class="trace-meta">
          模型：{{ selectedRun.model_provider }} / {{ selectedRun.model_name }}
          · 状态：{{ selectedRun.status }}
          · 总 Tokens：{{ selectedRun.total_tokens }}
          · 总耗时：{{ selectedRun.latency_ms }} ms
        </div>
      </div>

      <div v-if="traceLoading" class="muted">加载轨迹中…</div>
      <div v-else-if="!traceSpans.length" class="muted">暂无 Span 记录</div>
      <div v-else class="trace-list">
        <div v-for="sp in traceSpans" :key="sp.id" class="trace-span-card">
          <div class="trace-span-head">
            <span class="trace-step">Step {{ sp.step_index }}</span>
            <el-tag size="small" :type="spanTagType(sp.span_type)">{{ sp.span_type }}</el-tag>
            <strong class="trace-name">{{ sp.name }}</strong>
            <el-tag size="small" :type="sp.status === 'ok' ? 'success' : 'warning'">{{ sp.status }}</el-tag>
            <span class="trace-nums">{{ sp.latency_ms }} ms · {{ sp.tokens }} tokens</span>
          </div>
          <div class="trace-bar-bg">
            <div
              class="trace-bar-fill"
              :style="{ width: spanWidthPct(sp) + '%', background: spanBarColor(sp.span_type) }"
            />
          </div>
          <div v-if="sp.input_json" class="trace-io">
            <span class="trace-io-label">入参：</span>
            <code>{{ JSON.stringify(sp.input_json) }}</code>
          </div>
          <div v-if="sp.output_json" class="trace-io">
            <span class="trace-io-label">出参：</span>
            <code>{{ JSON.stringify(sp.output_json) }}</code>
          </div>
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import type {
  AgentRunSummary,
  AgentTraceSpan,
  ChatLog,
  LogQueryParams,
  WorkOrderItem,
} from '../types'
import { listLogs } from '../api/logs'
import {
  getAgentTraces,
  listAgentRuns,
  listWorkOrders,
  updateWorkOrderStatus,
} from '../api/agent'

const activeTab = ref<'chat' | 'agent' | 'workorders'>('chat')

// Tab 1：对话日志
const rows = ref<ChatLog[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(10)
const status = ref('')

// Tab 2：Agent 运行轨迹
const agentRuns = ref<AgentRunSummary[]>([])
const agentTotal = ref(0)
const agentPage = ref(1)
const agentPageSize = ref(10)
const agentStatus = ref('')

const traceDrawerVisible = ref(false)
const traceLoading = ref(false)
const selectedRun = ref<AgentRunSummary | null>(null)
const traceSpans = ref<AgentTraceSpan[]>([])

// Tab 3：工单台账
const workOrders = ref<WorkOrderItem[]>([])
const woEquipmentFilter = ref('')

// 阶段与颜色：检索（蓝）→ 精排（橙）→ 生成（绿）→ 准备（灰）
const PHASES = [
  { key: 'retrieve_ms', label: '检索', color: '#409eff' },
  { key: 'rerank_ms', label: '精排', color: '#e6a23c' },
  { key: 'llm_ms', label: '生成', color: '#67c23a' },
  { key: 'prepare_ms', label: '准备', color: '#909399' },
] as const

function totalOf(row: ChatLog): number {
  const t = row.timings || {}
  const sum = PHASES.reduce((acc, p) => acc + Number(t[p.key] || 0), 0)
  return Math.max(sum, Number(t.total_ms || 0), 1)
}

function phaseSegments(row: ChatLog) {
  const t = row.timings || {}
  const tot = totalOf(row)
  return PHASES
    .map((p) => ({ key: p.key, label: p.label, color: p.color, ms: Number(t[p.key] || 0) }))
    .filter((p) => p.ms > 0)
    .map((p) => ({ ...p, width: Math.max((p.ms / tot) * 100, 1) }))
}

function timingText(row: ChatLog): string {
  const t = row.timings || {}
  const parts = PHASES
    .filter((p) => Number(t[p.key] || 0) > 0)
    .map((p) => `${p.label} ${Number(t[p.key])} ms`)
  const ttft = t.first_token_ms ? `首字 ${t.first_token_ms} ms` : ''
  return [...parts, ttft, `总 ${row.latency_ms} ms`].filter(Boolean).join(' · ')
}

async function load() {
  const params: LogQueryParams = { page: page.value, page_size: pageSize.value }
  if (status.value) params.status = status.value
  const data = await listLogs(params)
  rows.value = data.items
  total.value = data.total
}

function onFilterChange() {
  page.value = 1
  load()
}

async function loadAgentRuns() {
  const data = await listAgentRuns({
    page: agentPage.value,
    page_size: agentPageSize.value,
    status: agentStatus.value || undefined,
  })
  agentRuns.value = data.items
  agentTotal.value = data.total
}

function onAgentFilterChange() {
  agentPage.value = 1
  loadAgentRuns()
}

async function openTraceDrawer(run: AgentRunSummary) {
  selectedRun.value = run
  traceDrawerVisible.value = true
  traceLoading.value = true
  try {
    traceSpans.value = await getAgentTraces(run.run_id)
  } finally {
    traceLoading.value = false
  }
}

const maxSpanLatency = computed(() =>
  Math.max(...traceSpans.value.map((s) => s.latency_ms || 0), 1),
)

function spanWidthPct(sp: AgentTraceSpan): number {
  if (!sp.latency_ms) return 2
  return Math.max((sp.latency_ms / maxSpanLatency.value) * 100, 3)
}

function spanBarColor(spanType: string): string {
  if (spanType === 'llm') return '#409eff'
  if (spanType === 'tool') return '#67c23a'
  if (spanType === 'approval') return '#e6a23c'
  return '#f56c6c'
}

function spanTagType(spanType: string): 'primary' | 'success' | 'warning' | 'danger' {
  if (spanType === 'llm') return 'primary'
  if (spanType === 'tool') return 'success'
  if (spanType === 'approval') return 'warning'
  return 'danger'
}

function runStatusTagType(s: string): 'success' | 'warning' | 'danger' | 'info' {
  if (s === 'completed') return 'success'
  if (s === 'awaiting_approval') return 'warning'
  if (s === 'failed' || s === 'rejected') return 'danger'
  return 'info'
}

async function loadWorkOrders() {
  workOrders.value = await listWorkOrders(woEquipmentFilter.value.trim() || undefined)
}

async function changeOrderStatus(row: WorkOrderItem, nextStatus: 'in_progress' | 'completed') {
  await updateWorkOrderStatus(row.order_no, nextStatus)
  ElMessage.success(`工单 ${row.order_no} 已更新为 ${nextStatus}`)
  await loadWorkOrders()
}

function priorityTagType(p: string): 'danger' | 'warning' | 'info' {
  if (p === 'critical' || p === 'high') return 'danger'
  if (p === 'medium') return 'warning'
  return 'info'
}

function woStatusTagType(s: string): 'success' | 'warning' | 'info' | 'danger' {
  if (s === 'completed') return 'success'
  if (s === 'in_progress') return 'warning'
  if (s === 'cancelled') return 'danger'
  return 'info'
}

function onTabChange(name: string | number) {
  if (name === 'agent') loadAgentRuns()
  if (name === 'workorders') loadWorkOrders()
}

onMounted(() => {
  load()
  loadAgentRuns()
  loadWorkOrders()
})
</script>

<style scoped>
.toolbar { display: flex; align-items: center; }
.phase-wrap { display: flex; align-items: center; gap: 8px; }
.phase-bar {
  flex: 1;
  display: flex;
  height: 10px;
  border-radius: 5px;
  overflow: hidden;
  background: #f0f2f5;
}
.phase-seg { display: block; height: 100%; }
.phase-total { font-size: 12px; color: #606266; white-space: nowrap; }
.muted { color: #c0c4cc; }

.trace-summary {
  padding: 12px;
  background: #f5f7fa;
  border-radius: 8px;
  margin-bottom: 14px;
  font-size: 13px;
}
.trace-meta { margin-top: 6px; color: #606266; }
.trace-span-card {
  border: 1px solid #ebeef5;
  border-radius: 8px;
  padding: 10px 12px;
  margin-bottom: 10px;
}
.trace-span-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.trace-step { font-size: 12px; color: #909399; }
.trace-name { font-size: 13px; }
.trace-nums { margin-left: auto; font-size: 12px; color: #606266; }
.trace-bar-bg {
  height: 6px;
  background: #f0f2f5;
  border-radius: 3px;
  overflow: hidden;
  margin: 8px 0;
}
.trace-bar-fill { height: 100%; border-radius: 3px; }
.trace-io {
  font-size: 12px;
  color: #606266;
  margin-top: 4px;
  word-break: break-all;
}
.trace-io-label { font-weight: 600; color: #303133; }
</style>
