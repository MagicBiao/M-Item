<template>
  <div class="m-page" style="max-width:900px">
    <div class="m-toolbar">
      <h3 class="m-title" style="margin:0"><el-icon><Memo /></el-icon> 计划</h3>
      <el-radio-group v-model="status" size="small" @change="load">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="active">进行中</el-radio-button>
        <el-radio-button value="done">已完成</el-radio-button>
        <el-radio-button value="archived">归档</el-radio-button>
      </el-radio-group>
      <div style="flex:1" />
      <el-button type="primary" :icon="Plus" @click="visible = true">新建计划</el-button>
    </div>

    <div class="m-grid" style="grid-template-columns:repeat(auto-fill,minmax(260px,1fr))">
      <div v-for="p in plans" :key="p.id" class="m-card m-item-card" @click="$router.push(`/plans/${p.id}`)">
        <div style="font-weight:600;margin-bottom:8px">{{ p.title }}</div>
        <div class="m-sub" style="margin-bottom:10px">
          {{ p.tasks_done }}/{{ p.tasks }} 项任务 · 关联 {{ p.items }} 个物品
        </div>
        <el-progress :percentage="p.tasks ? Math.round(p.tasks_done / p.tasks * 100) : 0"
                     :show-text="false" :stroke-width="6" />
        <div class="m-flex" style="margin-top:10px">
          <el-tag size="small" :type="p.status === 'active' ? 'success' : p.status === 'done' ? 'primary' : 'info'">
            {{ { active: '进行中', done: '已完成', archived: '已归档' }[p.status] }}
          </el-tag>
          <span class="m-sub" style="margin-left:auto">{{ (p.updated_at || '').slice(0, 10) }}</span>
        </div>
      </div>
      <el-empty v-if="!plans.length" description="还没有计划，比如：给朋友的装机清单、换房计划…" style="grid-column:1/-1" />
    </div>

    <el-dialog v-model="visible" title="新建计划" width="420px">
      <el-form label-width="70px">
        <el-form-item label="标题" required><el-input v-model="form.title" placeholder="如：好友装机计划" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="form.content" type="textarea" placeholder="初始说明（之后可在详情里编辑）" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" @click="create">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { api } from '../api'

const router = useRouter()
const plans = ref([])
const status = ref('')
const visible = ref(false)
const form = ref({ title: '', content: '' })

async function load() { plans.value = await api.listPlans({ status: status.value || undefined }) }

async function create() {
  if (!form.value.title.trim()) return ElMessage.warning('请填写标题')
  const r = await api.createPlan(form.value)
  visible.value = false
  form.value = { title: '', content: '' }
  router.push(`/plans/${r.id}`)
}

onMounted(load)
</script>
