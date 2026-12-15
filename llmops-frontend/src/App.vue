<template>
  <!-- 多用户登录 / 邮箱或手机号注册门户 -->
  <AuthPortal v-if="!authed" @authenticated="onAuthenticated" />

  <!-- 右上角界面切换：经典 / Nova -->
  <UiModeSwitch v-if="authed" />

  <!-- 新版 Nova 智控台 -->
  <NovaShell v-if="authed && uiMode === 'nova'" />

  <!-- 原有经典界面（带当前账号展示与退出登录） -->
  <div v-else-if="authed" class="layout">
    <aside>
      <h2>工业 LLMOps</h2>
      <p class="sub">Agent + RAG · 多用户隔离</p>

      <div v-if="currentUser" class="classic-user-card">
        <div class="cu-name">{{ currentUser.display_name }}</div>
        <div class="cu-acc">{{ currentUser.masked_account }}</div>
        <button type="button" class="cu-logout" @click="logout">退出登录</button>
      </div>

      <RouterLink to="/">Chat studio</RouterLink>
      <RouterLink to="/prompts">Prompt 编排</RouterLink>
      <RouterLink to="/knowledge">知识库</RouterLink>
      <RouterLink to="/logs">运行日志</RouterLink>
    </aside>
    <main><RouterView /></main>
  </div>
</template>

<script setup lang="ts">
import { defineAsyncComponent, onMounted, ref } from 'vue'
import AuthPortal from './components/AuthPortal.vue'
import UiModeSwitch from './components/UiModeSwitch.vue'
import { clearAuthSession, currentUser, fetchMe } from './api/auth'
import { uiMode } from './uiMode'

const NovaShell = defineAsyncComponent(() => import('./nova/NovaShell.vue'))

const authed = ref(!!localStorage.getItem('token'))

function onAuthenticated() {
  authed.value = true
}

function logout() {
  clearAuthSession(true)
}

onMounted(async () => {
  if (authed.value) {
    try {
      await fetchMe()
    } catch {
      // 若旧浏览器残留失效口令，自动清理并回到登录注册门户
      authed.value = false
      clearAuthSession(false)
    }
  }
})
</script>

<style>
body { margin: 0; font-family: Arial, "Microsoft YaHei", sans-serif; background: #f5f7fb; }
.layout { display: flex; min-height: 100vh; }
aside { width: 250px; background: #cdb4cd; color: #0a2025; padding: 20px; }
aside h2 { margin-bottom: 4px; }
.sub { color: #0fb0d8; font-size: 12px; margin-bottom: 16px; margin-top: 0; }
aside a { display: block; color: #0fb0d8; text-decoration: none; margin: 16px 0; }
aside a.router-link-exact-active { color: #ffffff; font-weight: bold; }
main { flex: 1; padding: 24px; }
.card { background: #fff; border-radius: 12px; padding: 18px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); margin-bottom: 16px; }

.classic-user-card {
  background: rgba(255, 255, 255, 0.55);
  border-radius: 10px;
  padding: 10px 12px;
  margin-bottom: 18px;
}
.cu-name {
  font-weight: 700;
  font-size: 13px;
  color: #1e293b;
}
.cu-acc {
  font-size: 11.5px;
  color: #475569;
  margin-top: 2px;
}
.cu-logout {
  margin-top: 8px;
  border: 1px solid #94a3b8;
  background: #fff;
  color: #334155;
  border-radius: 6px;
  padding: 3px 10px;
  font-size: 11.5px;
  cursor: pointer;
}
.cu-logout:hover {
  border-color: #ef4444;
  color: #ef4444;
}
</style>
