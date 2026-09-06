<template>
  <el-tag :type="meta.type" size="small" disable-transitions>{{ meta.label }}</el-tag>
</template>

<script setup>
import { computed } from 'vue'
import { STATUS } from '../constants'

const props = defineProps({ status: { type: String, required: true } })
const meta = computed(() => STATUS[props.status] || { label: props.status, type: 'info' })
</script>
