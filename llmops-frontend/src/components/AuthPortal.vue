<template>
  <div class="auth-portal">
    <div class="ap-grid" />
    <div class="ap-glow" />

    <div class="ap-card">
      <div class="ap-brand">
        <div class="ap-logo">
          <svg viewBox="0 0 32 32" width="32" height="32">
            <defs>
              <linearGradient id="apLogoG" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0" stop-color="#22d3ee" />
                <stop offset="1" stop-color="#a78bfa" />
              </linearGradient>
            </defs>
            <polygon points="16,2 29,9.5 29,22.5 16,30 3,22.5 3,9.5" fill="none" stroke="url(#apLogoG)" stroke-width="2" />
            <circle cx="16" cy="16" r="4.5" fill="url(#apLogoG)" />
            <path d="M16 6v5M16 21v5M7.5 11l4.3 2.5M20.2 18.5l4.3 2.5M7.5 21l4.3-2.5M20.2 13.5l4.3-2.5" stroke="url(#apLogoG)" stroke-width="1.4" />
          </svg>
        </div>
        <div>
          <h1 class="ap-title">NOVA <span>工业 LLMOps 智控台</span></h1>
          <p class="ap-subtitle">多租户隔离工作空间 · Agent · RAG · 可观测性</p>
        </div>
      </div>

      <div class="ap-tabs" role="tablist">
        <button
          type="button"
          :class="{ active: mode === 'login' }"
          @click="switchMode('login')"
        >
          账号登录
        </button>
        <button
          type="button"
          :class="{ active: mode === 'register' }"
          @click="switchMode('register')"
        >
          邮箱 / 手机号注册
        </button>
      </div>

      <form class="ap-form" @submit.prevent="submit">
        <div class="ap-field">
          <div class="ap-label-row">
            <label>邮箱或手机号</label>
            <span v-if="accountBadge" class="ap-badge" :class="accountBadge.kind">
              {{ accountBadge.text }}
            </span>
          </div>
          <input
            v-model.trim="form.account"
            type="text"
            autocomplete="username"
            placeholder="例如 user@company.com 或 13800138000"
            required
          />
        </div>

        <div v-if="mode === 'register'" class="ap-field">
          <div class="ap-label-row">
            <label>显示昵称（选填）</label>
            <span class="ap-hint">默认按账号自动生成</span>
          </div>
          <input
            v-model.trim="form.displayName"
            type="text"
            maxlength="32"
            placeholder="例如：一号车间张工"
          />
        </div>

        <div class="ap-field">
          <div class="ap-label-row">
            <label>{{ mode === 'register' ? '设置登录密码' : '登录密码' }}</label>
            <button type="button" class="ap-eye" @click="showPwd = !showPwd">
              {{ showPwd ? '隐藏' : '显示' }}
            </button>
          </div>
          <input
            v-model="form.password"
            :type="showPwd ? 'text' : 'password'"
            :autocomplete="mode === 'register' ? 'new-password' : 'current-password'"
            placeholder="至少 6 位字符"
            minlength="6"
            required
          />
        </div>

        <div v-if="mode === 'register'" class="ap-field">
          <div class="ap-label-row">
            <label>确认密码</label>
          </div>
          <input
            v-model="form.confirmPassword"
            :type="showPwd ? 'text' : 'password'"
            autocomplete="new-password"
            placeholder="再次输入登录密码"
            minlength="6"
            required
          />
        </div>

        <div v-if="errorMsg" class="ap-error">
          {{ errorMsg }}
        </div>

        <button type="submit" class="ap-submit" :disabled="submitting">
          {{ submitting ? '处理中…' : mode === 'login' ? '进入个人工作空间' : '立即注册并登录' }}
        </button>
      </form>

      <div class="ap-footer">
        <span>隔离策略：对话历史、运行日志、工单审批与上传文档按账号严格隔离；196 篇工厂标准知识库全员只读共享。</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { loginAccount, registerAccount } from '../api/auth'
import type { AuthUser } from '../types'

const emit = defineEmits<{
  (e: 'authenticated', user: AuthUser): void
}>()

const mode = ref<'login' | 'register'>('login')
const showPwd = ref(false)
const submitting = ref(false)
const errorMsg = ref('')

const form = reactive({
  account: '',
  displayName: '',
  password: '',
  confirmPassword: '',
})

const emailRe = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,24}$/
const cnPhoneRe = /^1[3-9]\d{9}$/
const intlPhoneRe = /^\+[1-9]\d{6,14}$/

const accountBadge = computed(() => {
  const raw = form.account.trim()
  if (!raw) return null
  if (raw.includes('@')) {
    return emailRe.test(raw)
      ? { kind: 'ok', text: '✓ 电子邮箱' }
      : { kind: 'warn', text: '邮箱格式待完善' }
  }
  let cleaned = raw.replace(/[\s\-()]/g, '')
  if (cleaned.startsWith('+86')) cleaned = cleaned.slice(3)
  else if (cleaned.startsWith('0086')) cleaned = cleaned.slice(4)
  else if (cleaned.length === 13 && cleaned.startsWith('861')) cleaned = cleaned.slice(2)

  if (cnPhoneRe.test(cleaned) || intlPhoneRe.test(cleaned)) {
    return { kind: 'ok', text: '✓ 手机号码' }
  }
  return { kind: 'warn', text: '请输入有效手机号或邮箱' }
})

function switchMode(next: 'login' | 'register') {
  mode.value = next
  errorMsg.value = ''
}

async function submit() {
  errorMsg.value = ''
  if (!form.account.trim()) {
    errorMsg.value = '请输入邮箱或手机号'
    return
  }
  if (form.password.length < 6) {
    errorMsg.value = '密码长度至少为 6 位'
    return
  }
  if (mode.value === 'register' && form.password !== form.confirmPassword) {
    errorMsg.value = '两次输入的密码不一致，请核对'
    return
  }

  submitting.value = true
  try {
    const res =
      mode.value === 'login'
        ? await loginAccount({
            account: form.account,
            password: form.password,
          })
        : await registerAccount({
            account: form.account,
            password: form.password,
            display_name: form.displayName || undefined,
          })
    emit('authenticated', res.user)
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : '请求失败，请稍后重试'
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.auth-portal {
  position: fixed;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  background: #060a14;
  color: #e2e8f0;
  font-family: 'Inter', 'PingFang SC', 'Microsoft YaHei', system-ui, sans-serif;
  overflow: auto;
}
.ap-grid {
  position: fixed;
  inset: 0;
  pointer-events: none;
  background-image:
    linear-gradient(rgba(56, 189, 248, 0.05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(56, 189, 248, 0.05) 1px, transparent 1px);
  background-size: 36px 36px;
  mask-image: radial-gradient(ellipse at 50% 35%, #000 28%, transparent 80%);
}
.ap-glow {
  position: fixed;
  inset: 0;
  pointer-events: none;
  background:
    radial-gradient(560px 320px at 25% 15%, rgba(34, 211, 238, 0.14), transparent 70%),
    radial-gradient(620px 340px at 80% 80%, rgba(139, 92, 246, 0.14), transparent 70%);
}
.ap-card {
  position: relative;
  z-index: 2;
  width: 100%;
  max-width: 420px;
  padding: 30px 32px 26px;
  border-radius: 16px;
  background: rgba(15, 23, 42, 0.82);
  border: 1px solid rgba(148, 163, 184, 0.18);
  box-shadow: 0 22px 60px rgba(0, 0, 0, 0.55), 0 0 0 1px rgba(56, 189, 248, 0.08);
  backdrop-filter: blur(18px);
}
.ap-brand {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 22px;
}
.ap-logo {
  display: flex;
  filter: drop-shadow(0 0 10px rgba(34, 211, 238, 0.45));
}
.ap-title {
  margin: 0;
  font-size: 18px;
  font-weight: 800;
  letter-spacing: 1.5px;
  background: linear-gradient(90deg, #06b6d4, #a78bfa);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.ap-title span {
  font-size: 14.5px;
  font-weight: 600;
  color: #f1f5f9;
  -webkit-text-fill-color: #f1f5f9;
  margin-left: 6px;
  letter-spacing: 0.5px;
}
.ap-subtitle {
  margin: 3px 0 0;
  font-size: 11.5px;
  color: #94a3b8;
}
.ap-tabs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
  padding: 4px;
  border-radius: 10px;
  background: rgba(2, 6, 23, 0.65);
  border: 1px solid rgba(148, 163, 184, 0.14);
  margin-bottom: 18px;
}
.ap-tabs button {
  height: 34px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: #94a3b8;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}
.ap-tabs button.active {
  color: #fff;
  background: linear-gradient(90deg, rgba(6, 182, 212, 0.32), rgba(139, 92, 246, 0.32));
  box-shadow: inset 0 0 0 1px rgba(56, 189, 248, 0.38);
}
.ap-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.ap-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.ap-label-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12.5px;
  color: #cbd5e1;
}
.ap-hint {
  font-size: 11px;
  color: #64748b;
}
.ap-badge {
  font-size: 11px;
  padding: 1px 7px;
  border-radius: 999px;
}
.ap-badge.ok {
  color: #34d399;
  background: rgba(52, 211, 153, 0.12);
  border: 1px solid rgba(52, 211, 153, 0.3);
}
.ap-badge.warn {
  color: #fbbf24;
  background: rgba(251, 191, 36, 0.12);
  border: 1px solid rgba(251, 191, 36, 0.28);
}
.ap-eye {
  border: none;
  background: transparent;
  color: #38bdf8;
  font-size: 11.5px;
  cursor: pointer;
  padding: 0;
}
.ap-field input {
  height: 38px;
  padding: 0 12px;
  border-radius: 9px;
  border: 1px solid rgba(148, 163, 184, 0.22);
  background: rgba(2, 6, 23, 0.72);
  color: #f8fafc;
  font-size: 13.5px;
  outline: none;
  transition: border-color 0.2s, box-shadow 0.2s;
}
.ap-field input:focus {
  border-color: #38bdf8;
  box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.15);
}
.ap-error {
  padding: 8px 11px;
  border-radius: 8px;
  background: rgba(248, 113, 113, 0.14);
  border: 1px solid rgba(248, 113, 113, 0.35);
  color: #fca5a5;
  font-size: 12.5px;
}
.ap-submit {
  margin-top: 4px;
  height: 40px;
  border: none;
  border-radius: 9px;
  background: linear-gradient(90deg, #06b6d4, #8b5cf6);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  letter-spacing: 0.5px;
  cursor: pointer;
  transition: opacity 0.2s, transform 0.1s;
}
.ap-submit:hover:not(:disabled) {
  opacity: 0.94;
}
.ap-submit:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.ap-footer {
  margin-top: 18px;
  padding-top: 13px;
  border-top: 1px solid rgba(148, 163, 184, 0.12);
  font-size: 11.5px;
  line-height: 1.55;
  color: #64748b;
}
</style>
