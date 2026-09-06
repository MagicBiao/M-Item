<template>
  <el-select :model-value="modelValue" filterable remote clearable
             :remote-method="search" :loading="loading"
             placeholder="搜索并选择物品"
             style="width: 100%"
             @update:model-value="$emit('update:modelValue', $event)">
    <el-option v-for="o in options" :key="o.id" :value="o.id" :label="o.name">
      <span class="m-flex" style="gap:8px">
        <img v-if="o.thumb_url" :src="o.thumb_url" class="m-thumb" style="width:26px;height:26px" />
        <el-icon v-else style="color:var(--m-text2)"><Box /></el-icon>
        <span>{{ o.name }}</span>
        <StatusTag :status="o.status" />
      </span>
    </el-option>
  </el-select>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api'
import StatusTag from './StatusTag.vue'

defineProps({ modelValue: { type: Number, default: null } })
defineEmits(['update:modelValue'])
const options = ref([])
const loading = ref(false)

async function search(kw) {
  loading.value = true
  try { options.value = await api.itemOptions(kw) } finally { loading.value = false }
}
onMounted(() => search(''))
</script>
