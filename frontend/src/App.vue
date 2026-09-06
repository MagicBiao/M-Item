<template>
  <router-view />
</template>

<script setup>
import { watch } from 'vue'
import { useRoute } from 'vue-router'
import { useSettingsStore } from './stores/settings'

const settings = useSettingsStore()
settings.load()

const route = useRoute()
watch(() => route.meta.title, (t) => {
  document.title = t ? `${t} · M-Item` : 'M-Item · M物品管理系统'
}, { immediate: true })
</script>
