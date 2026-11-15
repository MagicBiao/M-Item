<template>
  <div class="m-page" style="max-width:900px" v-if="full">
    <div class="m-toolbar">
      <el-button text :icon="ArrowLeft" @click="$router.push('/plans')">计划列表</el-button>
      <div style="flex:1" />
      <el-select v-model="status" size="small" style="width:110px" @change="saveStatus">
        <el-option value="active" label="进行中" />
        <el-option value="done" label="已完成" />
        <el-option value="archived" label="归档" />
      </el-select>
      <el-button type="danger" plain size="small" @click="delPlan">删除计划</el-button>
    </div>

    <div class="m-card m-card-pad">
      <el-input v-model="title" style="font-size:20px;font-weight:700" borderless
                @change="saveTitle" placeholder="计划标题">
        <template #prefix><el-icon><Memo /></el-icon></template>
      </el-input>
    </div>

    <!-- 得失汇总 -->
    <div class="m-card m-card-pad" style="margin-top:14px">
      <div class="m-title"><el-icon><Coin /></el-icon> 收支小计</div>
      <div style="display:flex;gap:14px;flex-wrap:wrap">
        <div class="sum-box">
          <div class="m-sub">购入合计</div>
          <div class="sum-num">{{ fmtMoney(full.totals.purchase_sum) }}</div>
        </div>
        <div class="sum-box">
          <div class="m-sub">售出合计</div>
          <div class="sum-num">{{ fmtMoney(full.totals.sale_sum) }}</div>
        </div>
        <div class="sum-box">
          <div class="m-sub">得失（售出 − 购入）</div>
          <div class="sum-num" :style="{ color: full.totals.diff >= 0 ? 'var(--el-color-success)' : 'var(--el-color-danger)' }">
            {{ full.totals.diff >= 0 ? '+' : '' }}{{ fmtMoney(full.totals.diff) }}
          </div>
        </div>
      </div>
      <div class="m-sub" style="margin-top:8px">金额取关联物品的购买记录最终价与售出记录最终价；像"朋友给了多少钱"这类收支可以直接记在下方正文里。</div>
    </div>

    <!-- 任务清单 -->
    <div class="m-card m-card-pad" style="margin-top:14px">
      <div class="m-title"><el-icon><List /></el-icon> 任务清单</div>
      <div class="m-toolbar">
        <el-input v-model="newTask" placeholder="添加任务，回车确认" style="flex:1;min-width:200px" @keyup.enter="addTask" />
        <el-button type="primary" :icon="Plus" @click="addTask">添加</el-button>
      </div>
      <div v-for="(t, i) in full.tasks" :key="t.id" class="task-row">
        <el-checkbox :model-value="t.done" @change="(v) => toggleTask(t, v)" />
        <el-input v-model="t.content" borderless style="flex:1"
                  :style="{ textDecoration: t.done ? 'line-through' : 'none', opacity: t.done ? 0.55 : 1 }"
                  @change="saveTask(t)" />
        <el-button link size="small" :disabled="i === 0" @click="moveTask(i, -1)"><el-icon><Top /></el-icon></el-button>
        <el-button link size="small" :disabled="i === full.tasks.length - 1" @click="moveTask(i, 1)"><el-icon><Bottom /></el-icon></el-button>
        <el-button link size="small" type="danger" @click="delTask(t)"><el-icon><Delete /></el-icon></el-button>
      </div>
      <el-empty v-if="!full.tasks.length" description="把计划拆成一步步的任务" :image-size="60" />
    </div>

    <!-- 编辑区 -->
    <div class="m-card m-card-pad" style="margin-top:14px">
      <div class="m-title">
        <el-icon><Document /></el-icon> 计划正文
        <div style="flex:1" />
        <el-radio-group v-model="contentMode" size="small">
          <el-radio-button value="edit">编辑</el-radio-button>
          <el-radio-button value="preview">预览</el-radio-button>
        </el-radio-group>
      </div>
      <el-input v-if="contentMode === 'edit'" v-model="content" type="textarea" :rows="10"
                placeholder="markdown 格式：预算、给付款项、时间安排等，随便记" @blur="saveContent" />
      <div v-else class="md-preview" v-html="rendered" />
      <div class="m-sub" style="margin-top:6px">支持 markdown；正文自动保存</div>
    </div>

    <!-- 关联物品 -->
    <div class="m-card m-card-pad" style="margin-top:14px">
      <div class="m-title">
        <el-icon><Box /></el-icon> 关联物品
        <div style="flex:1" />
        <el-button size="small" type="primary" :icon="Plus" @click="linkVisible = true">关联物品</el-button>
      </div>
      <div class="m-grid" style="grid-template-columns:repeat(auto-fill,minmax(230px,1fr))">
        <div v-for="it in full.items" :key="it.id" class="m-card m-item-card" style="padding:12px"
             @click="$router.push(`/items/${it.id}`)">
          <div style="display:flex;gap:10px">
            <img v-if="it.thumb_url" :src="it.thumb_url" class="m-thumb" />
            <div v-else class="m-empty-pic"><el-icon><Box /></el-icon></div>
            <div style="flex:1;min-width:0">
              <div style="font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ it.name }}</div>
              <StatusTag :status="it.status" style="margin-top:4px" />
              <div class="m-sub" style="margin-top:4px">
                购 {{ fmtMoney(it.cost) }}<template v-if="it.sale_price"> · 售 {{ fmtMoney(it.sale_price) }}</template>
              </div>
            </div>
          </div>
          <div style="text-align:right;margin-top:6px">
            <el-button link size="small" type="danger"
                       @click.stop="unlink(it)">移除关联</el-button>
          </div>
        </div>
        <el-empty v-if="!full.items.length" description="关联相关物品，点击可直达详情" :image-size="60"
                  style="grid-column:1/-1" />
      </div>
    </div>

    <el-dialog v-model="linkVisible" title="关联物品" width="420px">
      <ItemPicker v-model="linkItemId" />
      <template #footer>
        <el-button @click="linkVisible = false">取消</el-button>
        <el-button type="primary" @click="link">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft, Plus } from '@element-plus/icons-vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { api } from '../api'
import { confirmBox, fmtMoney } from '../constants'
import { useLoader } from '../composables/useLoader'
import StatusTag from '../components/StatusTag.vue'
import ItemPicker from '../components/ItemPicker.vue'

const route = useRoute()
const router = useRouter()
const id = computed(() => Number(route.params.id))
const full = ref(null)
const title = ref('')
const content = ref('')
const contentMode = ref('preview')
const status = ref('active')
const newTask = ref('')
const linkVisible = ref(false)
const linkItemId = ref(null)

// marked 不做消毒，必须过 DOMPurify 防存储型 XSS（计划正文可被任意写入）
const rendered = computed(() =>
  DOMPurify.sanitize(marked.parse(content.value || '', { async: false })))

// 详情加载：404（计划已删除）时跳回计划列表（S5）
const { run: runLoad } = useLoader({
  fetch: () => api.getPlanFull(id.value),
  apply: (data) => {
    title.value = data.plan.title
    content.value = data.plan.content
    status.value = data.plan.status
    full.value = data
  },
  onError: (e) => {
    if (e?.response?.status === 404) router.replace('/plans')
  },
})

function load() {
  return runLoad()
}

async function saveTitle() {
  await api.updatePlan(id.value, { title: title.value, content: content.value, status: status.value })
  ElMessage.success('已保存')
}

async function saveStatus() {
  await api.updatePlan(id.value, { title: title.value, content: content.value, status: status.value })
}

async function saveContent() {
  await api.updatePlan(id.value, { title: title.value, content: content.value, status: status.value })
}

async function addTask() {
  if (!newTask.value.trim()) return
  await api.addPlanTask(id.value, { content: newTask.value.trim() })
  newTask.value = ''
  load()
}

async function toggleTask(t, done) {
  await api.updatePlanTask(t.id, { done })
  load()
}

async function saveTask(t) {
  await api.updatePlanTask(t.id, { content: t.content })
}

async function moveTask(i, dir) {
  const ids = full.value.tasks.map((t) => t.id)
  const j = i + dir
  ;[ids[i], ids[j]] = [ids[j], ids[i]]
  await api.reorderPlanTasks(id.value, ids)
  load()
}

async function delTask(t) {
  await api.deletePlanTask(t.id)
  load()
}

async function link() {
  if (!linkItemId.value) return
  await api.linkPlanItem(id.value, linkItemId.value)
  linkVisible.value = false
  ElMessage.success('已关联')
  load()
}

async function unlink(it) {
  await api.unlinkPlanItem(id.value, it.id)
  load()
}

async function delPlan() {
  if (!await confirmBox('删除整个计划？（任务清单和关联关系会一并删除，物品不受影响）', '警告', { type: 'warning' })) return
  await api.deletePlan(id.value)
  router.push('/plans')
}

onMounted(load)
</script>

<style scoped>
.sum-box { flex: 1; min-width: 130px; background: var(--m-bg); border-radius: 10px; padding: 12px 14px; }
.sum-num { font-size: 18px; font-weight: 700; margin-top: 2px; font-variant-numeric: tabular-nums; }
.task-row { display: flex; align-items: center; gap: 6px; padding: 4px 0; }
.md-preview { line-height: 1.7; }
.md-preview :deep(h1) { font-size: 18px; }
.md-preview :deep(h2) { font-size: 16px; }
.md-preview :deep(h3) { font-size: 15px; }
</style>
