import { createApp } from 'vue'
import {
  ElAlert,
  ElButton,
  ElDrawer,
  ElForm,
  ElFormItem,
  ElInput,
  ElOption,
  ElPagination,
  ElSelect,
  ElSwitch,
  ElTabPane,
  ElTable,
  ElTableColumn,
  ElTabs,
  ElTag,
  ElUpload,
} from 'element-plus'
import 'element-plus/dist/index.css'
// 暗色变量只在 <html class="dark"> 时生效（Nova 模式），经典模式不受影响
import 'element-plus/theme-chalk/dark/css-vars.css'
import './uiMode'
import App from './App.vue'
import router from './router'

// 按需注册：原来 app.use(ElementPlus) 会把整个组件库（≈1 MB JS）打进首屏 bundle。
// 这里只注册模板里真正用到的组件，其余交给 tree-shaking。
const components = [
  ElAlert,
  ElButton,
  ElDrawer,
  ElForm,
  ElFormItem,
  ElInput,
  ElOption,
  ElPagination,
  ElSelect,
  ElSwitch,
  ElTabPane,
  ElTable,
  ElTableColumn,
  ElTabs,
  ElTag,
  ElUpload,
]

const app = createApp(App)
components.forEach((component) => {
  app.component(component.name as string, component)
})
app.use(router).mount('#app')
