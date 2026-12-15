// 多用户注册、登录、会话状态管理
import { ref } from 'vue'
import type { AuthTokenResponse, AuthUser } from '../types'
import { http } from './request'

const USER_STORAGE_KEY = 'auth_user'

function loadCachedUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_STORAGE_KEY)
    return raw ? (JSON.parse(raw) as AuthUser) : null
  } catch {
    return null
  }
}

export const currentUser = ref<AuthUser | null>(loadCachedUser())

export function setAuthSession(token: string, user: AuthUser) {
  localStorage.setItem('token', token)
  localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user))
  currentUser.value = user
}

export function clearAuthSession(reload = true) {
  localStorage.removeItem('token')
  localStorage.removeItem(USER_STORAGE_KEY)
  currentUser.value = null
  if (reload) {
    location.reload()
  }
}

export async function registerAccount(payload: {
  account: string
  password: string
  display_name?: string
}): Promise<AuthTokenResponse> {
  const baseURL = import.meta.env.VITE_API_BASE_URL as string
  const resp = await fetch(`${baseURL}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  const data = await resp.json().catch(() => ({}))
  if (!resp.ok) {
    throw new Error(data?.detail || `注册失败（HTTP ${resp.status}）`)
  }
  const typed = data as AuthTokenResponse
  setAuthSession(typed.access_token, typed.user)
  return typed
}

export async function loginAccount(payload: {
  account: string
  password: string
}): Promise<AuthTokenResponse> {
  const baseURL = import.meta.env.VITE_API_BASE_URL as string
  const resp = await fetch(`${baseURL}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  const data = await resp.json().catch(() => ({}))
  if (!resp.ok) {
    throw new Error(data?.detail || `登录失败（HTTP ${resp.status}）`)
  }
  const typed = data as AuthTokenResponse
  setAuthSession(typed.access_token, typed.user)
  return typed
}

export async function fetchMe(): Promise<AuthUser> {
  const user = await http.get<AuthUser>('/auth/me')
  localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user))
  currentUser.value = user
  return user
}

export async function changePassword(payload: {
  old_password: string
  new_password: string
}): Promise<AuthTokenResponse> {
  const res = await http.post<AuthTokenResponse>('/auth/change-password', payload)
  setAuthSession(res.access_token, res.user)
  return res
}

export async function logoutAllDevices(): Promise<void> {
  try {
    await http.post('/auth/logout-all')
  } finally {
    clearAuthSession(true)
  }
}
