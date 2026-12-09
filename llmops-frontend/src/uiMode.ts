// 前端界面模式：classic = 原有界面（完全保留），nova = 新版「智控台」界面。
// 选择持久化在 localStorage，刷新后保持；同时给 <html> 挂 dark class，
// 让 Element Plus 组件在 Nova 下自动切换为暗色变量。
import { ref, watch } from 'vue'

export type UiMode = 'classic' | 'nova'

const KEY = 'ui_mode'

function readInitial(): UiMode {
  const saved = localStorage.getItem(KEY)
  return saved === 'classic' ? 'classic' : 'nova'
}

export const uiMode = ref<UiMode>(readInitial())

function applyHtmlClass(mode: UiMode) {
  document.documentElement.classList.toggle('dark', mode === 'nova')
  document.documentElement.classList.toggle('nova-mode', mode === 'nova')
}

applyHtmlClass(uiMode.value)

watch(uiMode, (mode) => {
  localStorage.setItem(KEY, mode)
  applyHtmlClass(mode)
})

export function toggleUiMode() {
  uiMode.value = uiMode.value === 'nova' ? 'classic' : 'nova'
}
