<template>
  <div class="m-page tag-page">
    <div class="m-toolbar">
      <h3 class="m-title" style="margin:0"><el-icon><CollectionTag /></el-icon> 标签管理</h3>
      <div style="flex:1" />
      <el-button type="primary" :icon="Plus" @click="open()">新建标签</el-button>
    </div>

    <div class="m-card tag-table">
      <el-table :data="tags" size="small">
        <el-table-column label="标签" min-width="140">
          <template #default="{ row }">
            <span class="m-tag-item" :style="row.color ? { background: row.color, color: '#fff', borderColor: row.color } : {}">{{ row.name }}</span>
          </template>
        </el-table-column>
        <el-table-column label="隐藏标签" width="100">
          <template #default="{ row }">
            <el-tag v-if="row.is_hidden" size="small" type="info">隐藏</el-tag>
            <span v-else class="m-sub">否</span>
          </template>
        </el-table-column>
        <el-table-column label="使用数" width="90" prop="usage_count" />
        <el-table-column label="操作" width="150" align="right">
          <template #default="{ row }">
            <el-button link size="small" @click="open(row)">编辑</el-button>
            <el-button link size="small" type="danger" @click="del(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>
    <p class="m-sub" style="margin-top:10px">
      隐藏标签用于其他功能内部标记物品，物品列表中默认不展示，方便后续扩展（如自动统计、智能分组）。
    </p>

    <el-dialog v-model="visible" :title="form.id ? '编辑标签' : '新建标签'" width="380px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="名称" required><el-input v-model="form.name" maxlength="100" /></el-form-item>
        <el-form-item label="颜色"><el-color-picker v-model="form.color" /></el-form-item>
        <el-form-item label="隐藏标签"><el-switch v-model="form.is_hidden" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { api } from '../api'
import { confirmBox } from '../constants'

const tags = ref([])
const visible = ref(false)
const form = reactive({ id: null, name: '', color: null, is_hidden: false })

async function load() { tags.value = await api.listTags() }

function open(row) {
  Object.assign(form, row ? { ...row } : { id: null, name: '', color: null, is_hidden: false })
  visible.value = true
}

async function save() {
  if (!form.name.trim()) return ElMessage.warning('请填写名称')
  if (form.id) await api.updateTag(form.id, { ...form })
  else await api.createTag({ ...form })
  ElMessage.success('已保存')
  visible.value = false
  load()
}

async function del(row) {
  if (!await confirmBox(`删除标签「${row.name}」？物品上的该标签会一并移除。`, '确认')) return
  await api.deleteTag(row.id)
  load()
}

onMounted(load)
</script>

<style scoped>
.tag-page { max-width: 760px; min-height: 100%; display: flex; flex-direction: column; }
.tag-table { padding: 8px; flex: 1; }
</style>
