<template>
  <el-tree-select
    :model-value="modelValue"
    :data="tree"
    :props="{ label: 'name', children: 'children' }"
    node-key="id"
    check-strictly
    :render-after-expand="false"
    clearable
    filterable
    :placeholder="placeholder"
    style="width: 100%"
    @update:model-value="$emit('update:modelValue', $event)"
  >
    <template #default="{ data }">
      <span class="m-flex" style="gap:6px">
        <el-tag v-if="data.code" size="small" type="info" effect="plain">{{ data.code }}</el-tag>
        {{ data.name }}
      </span>
    </template>
  </el-tree-select>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api'

defineProps({
  modelValue: { type: Number, default: null },
  placeholder: { type: String, default: '选择存放位置（可留空）' },
})
defineEmits(['update:modelValue'])
const tree = ref([])
onMounted(async () => { tree.value = await api.locationTree() })

defineExpose({ reload: async () => { tree.value = await api.locationTree() } })
</script>
