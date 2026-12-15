<template>
  <div class="nova-shell">
    <div class="nv-bg-grid" />
    <div class="nv-bg-glow" />

    <header class="nv-topbar">
      <div class="nv-brand" @click="router.push('/')">
        <div class="nv-logo">
          <svg viewBox="0 0 32 32" width="26" height="26">
            <defs>
              <linearGradient id="nvLogoG" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0" stop-color="#22d3ee" />
                <stop offset="1" stop-color="#a78bfa" />
              </linearGradient>
            </defs>
            <polygon points="16,2 29,9.5 29,22.5 16,30 3,22.5 3,9.5" fill="none" stroke="url(#nvLogoG)" stroke-width="2" />
            <circle cx="16" cy="16" r="4.5" fill="url(#nvLogoG)" />
            <path d="M16 6v5M16 21v5M7.5 11l4.3 2.5M20.2 18.5l4.3 2.5M7.5 21l4.3-2.5M20.2 13.5l4.3-2.5" stroke="url(#nvLogoG)" stroke-width="1.4" />
          </svg>
        </div>
        <div>
          <div class="nv-brand-title">NOVA <span>工业智控台</span></div>
          <div class="nv-brand-sub">Agent · RAG · Observability</div>
        </div>
      </div>

      <nav class="nv-nav">
        <RouterLink v-for="n in navs" :key="n.to" :to="n.to" class="nv-nav-item" :class="{ active: isActive(n.to) }">
          <span class="nv-nav-ico" v-html="n.icon" />
          {{ n.label }}
        </RouterLink>
      </nav>

      <div class="nv-health" :class="health" :title="healthText">
        <span class="nv-health-dot" />
        <span>{{ healthText }}</span>
      </div>

      <div v-if="currentUser" class="nv-user-pill">
        <span class="nv-user-avatar">{{ (currentUser.display_name || 'U').slice(0, 1).toUpperCase() }}</span>
        <span class="nv-user-meta" :title="currentUser.masked_account">
          <b>{{ currentUser.display_name }}</b>
          <em>{{ currentUser.masked_account }}</em>
        </span>
        <button type="button" class="nv-logout-btn" title="退出当前账号" @click="clearAuthSession(true)">
          退出
        </button>
      </div>
    </header>

    <div class="nv-body">
      <KeepAlive>
        <NovaChat v-if="route.path === '/'" />
      </KeepAlive>
      <div v-if="route.path !== '/'" class="nv-page" :class="{ 'nv-page-classic': route.path !== '/dashboard' }">
        <RouterView />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import NovaChat from './NovaChat.vue'
import { getChatOptions } from '../api/chat'
import { clearAuthSession, currentUser } from '../api/auth'

const route = useRoute()
const router = useRouter()

const navs = [
  { to: '/', label: '对话工作台', icon: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>' },
  { to: '/dashboard', label: '运维看板', icon: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 3v18h18"/><path d="M7 15l4-5 3 3 5-7"/></svg>' },
  { to: '/prompts', label: 'Prompt 编排', icon: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 6h16M4 12h10M4 18h7"/></svg>' },
  { to: '/knowledge', label: '知识库', icon: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>' },
  { to: '/logs', label: '运行日志', icon: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/></svg>' },
]

function isActive(to: string) {
  return to === '/' ? route.path === '/' : route.path.startsWith(to)
}

// 轻量健康探针：读 /chat/options（只读配置，不触发模型加载）
const health = ref<'ok' | 'down' | 'pending'>('pending')
const healthText = computed(() =>
  health.value === 'ok' ? '服务在线' : health.value === 'down' ? '服务离线' : '探测中…',
)
let timer: number | undefined
async function probe() {
  try {
    await getChatOptions()
    health.value = 'ok'
  } catch {
    health.value = 'down'
  }
}
onMounted(() => {
  probe()
  timer = window.setInterval(probe, 30000)
})
onBeforeUnmount(() => window.clearInterval(timer))
</script>

<style>
/* ===== Nova 主题变量与全局覆盖（仅在 .nova-shell 内生效） ===== */
.nova-shell {
  --nv-bg: #060a14;
  --nv-bg2: #0a1120;
  --nv-panel: rgba(15, 23, 42, 0.72);
  --nv-panel-solid: #0f172a;
  --nv-border: rgba(148, 163, 184, 0.14);
  --nv-border-hi: rgba(56, 189, 248, 0.45);
  --nv-text: #e2e8f0;
  --nv-text-dim: #94a3b8;
  --nv-text-mute: #64748b;
  --nv-cyan: #22d3ee;
  --nv-blue: #38bdf8;
  --nv-violet: #a78bfa;
  --nv-green: #34d399;
  --nv-amber: #fbbf24;
  --nv-red: #f87171;
  --nv-grad: linear-gradient(90deg, #06b6d4, #8b5cf6);
  --nv-mono: 'JetBrains Mono', 'Cascadia Code', Consolas, 'SFMono-Regular', monospace;

  position: fixed;
  inset: 0;
  display: flex;
  flex-direction: column;
  background: var(--nv-bg);
  color: var(--nv-text);
  font-family: 'Inter', 'PingFang SC', 'Microsoft YaHei', system-ui, sans-serif;
  overflow: hidden;
}
.nova-shell *::-webkit-scrollbar { width: 8px; height: 8px; }
.nova-shell *::-webkit-scrollbar-thumb { background: rgba(148, 163, 184, 0.18); border-radius: 8px; }
.nova-shell *::-webkit-scrollbar-thumb:hover { background: rgba(148, 163, 184, 0.32); }
.nova-shell *::-webkit-scrollbar-track { background: transparent; }

/* 在 Nova 中复用经典页面（Prompt / 知识库 / 日志）时的暗色适配 */
.nova-shell .nv-page-classic .card {
  background: var(--nv-panel);
  border: 1px solid var(--nv-border);
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.25);
  backdrop-filter: blur(12px);
}
.nova-shell .nv-page-classic h1 {
  font-size: 22px;
  font-weight: 700;
  margin: 4px 0 18px;
  background: linear-gradient(90deg, #e2e8f0, #93c5fd);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.nova-shell .nv-page-classic .el-table {
  --el-table-bg-color: transparent;
  --el-table-tr-bg-color: transparent;
  --el-table-header-bg-color: rgba(30, 41, 59, 0.6);
  --el-table-row-hover-bg-color: rgba(56, 189, 248, 0.06);
  --el-table-border-color: var(--nv-border);
}
.nova-shell .el-select__wrapper,
.nova-shell .el-input__wrapper,
.nova-shell .el-textarea__inner {
  background-color: rgba(2, 6, 23, 0.55);
}
</style>

<style scoped>
.nv-bg-grid {
  position: absolute;
  inset: 0;
  pointer-events: none;
  background-image:
    linear-gradient(rgba(56, 189, 248, 0.045) 1px, transparent 1px),
    linear-gradient(90deg, rgba(56, 189, 248, 0.045) 1px, transparent 1px);
  background-size: 36px 36px;
  mask-image: radial-gradient(ellipse at 50% 0%, #000 30%, transparent 80%);
}
.nv-bg-glow {
  position: absolute;
  inset: 0;
  pointer-events: none;
  background:
    radial-gradient(600px 300px at 15% -5%, rgba(34, 211, 238, 0.12), transparent 70%),
    radial-gradient(700px 360px at 90% 0%, rgba(139, 92, 246, 0.12), transparent 70%);
}
.nv-topbar {
  position: relative;
  z-index: 2;
  height: 58px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 0 176px 0 20px; /* 右侧给界面切换按钮留位 */
  border-bottom: 1px solid var(--nv-border);
  background: rgba(6, 10, 20, 0.7);
  backdrop-filter: blur(14px);
}
.nv-user-pill {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px 4px 5px;
  border-radius: 999px;
  border: 1px solid var(--nv-border);
  background: rgba(15, 23, 42, 0.72);
}
.nv-user-avatar {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11.5px;
  font-weight: 700;
  color: #fff;
  background: var(--nv-grad);
}
.nv-user-meta {
  display: flex;
  flex-direction: column;
  line-height: 1.15;
  max-width: 120px;
}
.nv-user-meta b {
  font-size: 11.5px;
  color: var(--nv-text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.nv-user-meta em {
  font-style: normal;
  font-size: 10px;
  color: var(--nv-text-mute);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.nv-logout-btn {
  border: 1px solid rgba(148, 163, 184, 0.22);
  background: rgba(2, 6, 23, 0.55);
  color: var(--nv-text-dim);
  border-radius: 999px;
  padding: 3px 9px;
  font-size: 11px;
  cursor: pointer;
  transition: all 0.2s;
}
.nv-logout-btn:hover {
  color: #fca5a5;
  border-color: rgba(248, 113, 113, 0.45);
  background: rgba(248, 113, 113, 0.12);
}
.nv-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
}
.nv-logo {
  display: flex;
  filter: drop-shadow(0 0 8px rgba(34, 211, 238, 0.5));
  animation: nvSpin 18s linear infinite;
}
@keyframes nvSpin { to { transform: rotate(360deg); } }
.nv-brand-title {
  font-weight: 800;
  letter-spacing: 2px;
  font-size: 15px;
  background: var(--nv-grad);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.nv-brand-title span {
  letter-spacing: 1px;
  font-weight: 600;
  color: var(--nv-text);
  -webkit-text-fill-color: var(--nv-text);
  margin-left: 4px;
  font-size: 13px;
}
.nv-brand-sub {
  font-size: 10px;
  color: var(--nv-text-mute);
  letter-spacing: 1.5px;
  margin-top: 1px;
}
.nv-nav {
  display: flex;
  gap: 4px;
  flex: 1;
}
.nv-nav-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 7px 14px;
  border-radius: 8px;
  color: var(--nv-text-dim);
  text-decoration: none;
  font-size: 13px;
  border: 1px solid transparent;
  transition: all 0.2s;
}
.nv-nav-ico { display: flex; }
.nv-nav-item:hover {
  color: var(--nv-text);
  background: rgba(148, 163, 184, 0.08);
}
.nv-nav-item.active {
  color: #fff;
  border-color: rgba(56, 189, 248, 0.35);
  background: linear-gradient(90deg, rgba(6, 182, 212, 0.18), rgba(139, 92, 246, 0.18));
  box-shadow: inset 0 0 12px rgba(56, 189, 248, 0.12);
}
.nv-health {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12px;
  color: var(--nv-text-dim);
  padding: 5px 11px;
  border-radius: 999px;
  border: 1px solid var(--nv-border);
}
.nv-health-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--nv-text-mute);
}
.nv-health.ok .nv-health-dot {
  background: var(--nv-green);
  box-shadow: 0 0 0 0 rgba(52, 211, 153, 0.6);
  animation: nvPing 2s infinite;
}
.nv-health.down .nv-health-dot { background: var(--nv-red); }
@keyframes nvPing {
  0% { box-shadow: 0 0 0 0 rgba(52, 211, 153, 0.55); }
  80%, 100% { box-shadow: 0 0 0 7px rgba(52, 211, 153, 0); }
}
.nv-body {
  position: relative;
  z-index: 1;
  flex: 1;
  min-height: 0;
  display: flex;
}
.nv-page {
  flex: 1;
  overflow: auto;
  padding: 22px 28px;
}
</style>
