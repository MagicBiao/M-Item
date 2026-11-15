<template>
  <!-- 全局中文语言包：组件按需注册后通过 ElConfigProvider 配置 locale -->
  <el-config-provider :locale="zhCn">
    <router-view />
  </el-config-provider>
</template>

<script setup>
import { watch } from 'vue'
import { useRoute } from 'vue-router'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { useSettingsStore } from './stores/settings'

const settings = useSettingsStore()
settings.load()

const route = useRoute()
watch(() => route.meta.title, (t) => {
  document.title = t ? `${t} · M-Item` : 'M-Item · M物品管理系统'
}, { immediate: true })
</script>
