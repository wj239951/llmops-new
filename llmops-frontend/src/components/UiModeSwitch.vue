<template>
  <div class="ui-switch" :class="uiMode" role="group" aria-label="界面切换">
    <span class="ui-switch-thumb" />
    <button type="button" :class="{ on: uiMode === 'classic' }" title="切换到经典界面" @click="uiMode = 'classic'">
      经典
    </button>
    <button type="button" :class="{ on: uiMode === 'nova' }" title="切换到 Nova 智控台" @click="uiMode = 'nova'">
      ✦ Nova
    </button>
  </div>
</template>

<script setup lang="ts">
import { uiMode } from '../uiMode'
</script>

<style scoped>
.ui-switch {
  position: fixed;
  top: 14px;
  right: 18px;
  z-index: 3000;
  display: flex;
  padding: 3px;
  border-radius: 999px;
  font-size: 12px;
  font-family: inherit;
  user-select: none;
  backdrop-filter: blur(10px);
  transition: background 0.3s, box-shadow 0.3s, border-color 0.3s;
}
.ui-switch.classic {
  background: rgba(255, 255, 255, 0.92);
  border: 1px solid #dcdfe6;
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.08);
}
.ui-switch.nova {
  background: rgba(10, 16, 30, 0.85);
  border: 1px solid rgba(56, 189, 248, 0.35);
  box-shadow: 0 0 18px rgba(34, 211, 238, 0.18);
}
.ui-switch button {
  position: relative;
  z-index: 1;
  width: 66px;
  height: 26px;
  border: none;
  background: transparent;
  cursor: pointer;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.5px;
  transition: color 0.25s;
}
.ui-switch.classic button { color: #606266; }
.ui-switch.nova button { color: #7c8aa5; }
.ui-switch button.on { color: #fff !important; }
.ui-switch-thumb {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 66px;
  height: 26px;
  border-radius: 999px;
  transition: transform 0.35s cubic-bezier(0.65, 0, 0.35, 1), background 0.35s;
}
.ui-switch.classic .ui-switch-thumb {
  background: #409eff;
}
.ui-switch.nova .ui-switch-thumb {
  transform: translateX(66px);
  background: linear-gradient(90deg, #06b6d4, #8b5cf6);
  box-shadow: 0 0 12px rgba(139, 92, 246, 0.6);
}
</style>
