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
        <el-icon v-if="data.icon"><component :is="data.icon" /></el-icon>
        <img v-else-if="data.icon_image_url" :src="data.icon_image_url"
             style="width:16px;height:16px;border-radius:4px;object-fit:cover" />
        {{ data.name }}
        <span class="m-sub">({{ data.item_count }})</span>
      </span>
    </template>
  </el-tree-select>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api'

defineProps({
  modelValue: { type: Number, default: null },
  placeholder: { type: String, default: '选择分类（可留空）' },
})
defineEmits(['update:modelValue'])
const tree = ref([])
onMounted(async () => { tree.value = await api.categoryTree() })

defineExpose({ reload: async () => { tree.value = await api.categoryTree() } })
</script>
