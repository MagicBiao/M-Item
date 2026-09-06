<template>
  <div class="m-page" style="max-width:760px">
    <div class="m-card m-card-pad">
      <div class="m-title"><el-icon><List /></el-icon> 待办</div>
      <div class="m-toolbar" style="margin-bottom:0">
        <el-input v-model="newTitle" placeholder="要做点什么？如：给 NAS 加内存 / 卖掉旧手机"
                  style="flex:1;min-width:180px" @keyup.enter="add" />
        <ItemPicker v-model="newItemId" style="width:200px" placeholder="关联物品(可选)" />
        <el-button type="primary" :icon="Plus" @click="add">添加</el-button>
      </div>
      <div class="m-sub" style="margin-top:8px">
        关联物品后可一键跳转编辑状态（比如"要卖哪个物品"），适合快速流转。
      </div>
    </div>

    <div class="m-card" style="margin-top:14px;padding:8px 14px">
      <el-tabs v-model="doneFilter">
        <el-tab-pane label="进行中" name="open" />
        <el-tab-pane label="已完成" name="done" />
      </el-tabs>
      <div v-for="t in list" :key="t.id"
           class="todo-row" :class="{ done: t.done }">
        <el-checkbox :model-value="t.done" @change="(v) => toggle(t, v)" />
        <div style="flex:1;min-width:0">
          <div :style="{ textDecoration: t.done ? 'line-through' : 'none' }">{{ t.title }}</div>
          <div v-if="t.notes" class="m-sub">{{ t.notes }}</div>
        </div>
        <el-button v-if="t.item_id" link type="primary" size="small"
                   @click="$router.push(`/items/${t.item_id}`)">
          {{ t.item_name || '查看物品' }} →
        </el-button>
        <el-button link size="small" type="danger" @click="del(t)"><el-icon><Delete /></el-icon></el-button>
      </div>
      <el-empty v-if="!list.length" :description="doneFilter === 'open' ? '空空如也，添加一条吧' : '还没有完成记录'" :image-size="70" />
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { api } from '../api'
import ItemPicker from '../components/ItemPicker.vue'

const doneFilter = ref('open')
const list = ref([])
const newTitle = ref('')
const newItemId = ref(null)

async function load() {
  list.value = await api.listTodos({ done: doneFilter.value === 'done' })
}

async function add() {
  if (!newTitle.value.trim()) return
  await api.createTodo({ title: newTitle.value.trim(), item_id: newItemId.value })
  newTitle.value = ''
  newItemId.value = null
  load()
}

async function toggle(t, done) {
  await api.updateTodo(t.id, { done })
  load()
}

async function del(t) {
  await api.deleteTodo(t.id)
  ElMessage.success('已删除')
  load()
}

watch(doneFilter, load)
onMounted(load)
</script>

<style scoped>
.todo-row {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 4px; border-bottom: 1px solid var(--m-border);
}
.todo-row:last-child { border-bottom: none; }
.todo-row.done { opacity: 0.55; }
</style>
