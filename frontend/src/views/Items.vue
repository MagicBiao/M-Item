<template>
  <div class="m-page" style="max-width:1440px">
    <div class="m-toolbar">
      <h3 class="m-title" style="margin:0 6px 0 0">{{ pageLabel }}</h3>
      <el-input v-model="filters.keyword" placeholder="搜索名称 / SN / 备注" clearable
                style="width:200px" :prefix-icon="Search" @change="search" @clear="search" />
      <el-select v-model="filters.status" placeholder="状态" clearable style="width:110px" @change="search">
        <el-option v-for="s in STATUS_FILTER_OPTIONS" :key="s.value" :value="s.value" :label="s.label" />
      </el-select>
      <CategoryTreeSelect v-model="filters.category_id" placeholder="分类" style="width:160px" @update:model-value="search" />
      <LocationTreeSelect v-model="filters.location_id" placeholder="存放位置" style="width:160px" @update:model-value="search" />
      <el-select v-model="filters.tag_id" placeholder="标签" clearable style="width:130px" @change="search">
        <el-option v-for="t in tags" :key="t.id" :value="t.id" :label="t.name" />
      </el-select>
      <el-checkbox v-model="filters.top" label="仅顶层" @change="search" />
      <div style="flex:1" />
        <el-radio-group v-model="view">
          <el-radio-button value="card"><el-icon><Grid /></el-icon></el-radio-button>
          <el-radio-button value="table"><el-icon><Expand /></el-icon></el-radio-button>
        </el-radio-group>
      <el-button type="primary" :icon="Plus" @click="$router.push(addRoute)">{{ addLabel }}</el-button>
    </div>

      <!-- 批量操作栏 -->
      <div v-if="selected.length" class="m-card" style="padding:8px 14px;margin-bottom:12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <span>已选 <b>{{ selected.length }}</b> 项</span>
        <el-divider direction="vertical" />
        <el-dropdown @command="batchStatus">
          <el-button size="small">修改状态<el-icon><ArrowDown /></el-icon></el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item v-for="s in STATUS_OPTIONS" :key="s.value" :command="s.value">{{ s.label }}</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
        <el-button size="small" @click="batchDialog = 'tag'">打标签</el-button>
        <el-button size="small" @click="batchDialog = 'category'">移动分类</el-button>
        <el-button size="small" @click="batchDialog = 'location'">移动位置</el-button>
        <el-button size="small" type="danger" plain @click="batchDialog = 'delete'">删除</el-button>
        <el-button size="small" text @click="clearSel">取消选择</el-button>
      </div>

      <!-- 卡片视图 -->
      <div v-if="view === 'card'" class="m-grid">
        <div v-for="it in rows" :key="it.id" class="m-card m-item-card"
             :class="{ 'sel-ring': selSet.has(it.id) }" @click="goDetail(it)">
          <div style="display:flex;gap:12px">
            <el-checkbox v-if="selectable" :model-value="selSet.has(it.id)"
                         @click.stop @change="toggleSel(it.id)" style="position:absolute;margin-left:-4px;margin-top:-4px" />
            <img v-if="it.thumb_url" :src="it.thumb_url" class="m-thumb" @click.stop="goDetail(it)" />
            <div v-else class="m-empty-pic"><el-icon :size="22"><Box /></el-icon></div>
            <div style="min-width:0;flex:1">
              <div style="font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
                {{ it.name }}
                <el-tag v-if="it.item_type === 'virtual'" size="small" effect="plain" style="margin-left:4px">
                  {{ VIRTUAL_TYPE[it.virtual_type]?.label || '虚拟' }}
                </el-tag>
              </div>
              <div class="m-sub" style="margin:4px 0">
                {{ it.category_name || '未分类' }}<template v-if="it.location_path"> · 📍{{ it.location_path }}</template>
              </div>
              <div class="m-flex" style="flex-wrap:wrap;gap:6px">
                <StatusTag :status="it.status" />
                <span class="m-mono" style="font-size:13px">
                  {{ priceText(it) }}
                  <span v-if="deltaOf(it)" :class="deltaClass(deltaOf(it).value)"
                        style="font-size:12px">({{ deltaOf(it).text }})</span>
                </span>
              </div>
              <div style="margin-top:4px">
                <span v-for="t in it.tags" :key="t.id" class="m-tag-item">{{ t.name }}</span>
              </div>
            </div>
          </div>
        </div>
        <el-empty v-if="!rows.length" description="没有物品" style="grid-column:1/-1" />
      </div>

      <!-- 表格视图 -->
      <div v-else class="m-card" style="padding:6px">
        <el-table :data="rows" @selection-change="(v) => (selected = v)">
          <el-table-column type="selection" width="40" />
          <el-table-column label="物品" min-width="220">
            <template #default="{ row }">
              <div class="m-flex" style="cursor:pointer" @click="goDetail(row)">
                <img v-if="row.thumb_url" :src="row.thumb_url" class="m-thumb" style="width:40px;height:40px" />
                <div v-else class="m-empty-pic" style="width:40px;height:40px"><el-icon><Box /></el-icon></div>
                <div>
                  <div>{{ row.name }}
                    <el-tag v-if="row.parent_item_id" size="small" effect="plain">子物品</el-tag>
                  </div>
                  <div class="m-sub">{{ row.category_name || '未分类' }}</div>
                </div>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="80"><template #default="{ row }"><StatusTag :status="row.status" /></template></el-table-column>
          <el-table-column label="位置" min-width="140"><template #default="{ row }"><span class="m-sub">{{ row.location_path || '—' }}</span></template></el-table-column>
          <el-table-column label="当前价值" width="140" align="right">
            <template #default="{ row }">
              <span class="m-mono">{{ priceText(row) }}</span>
              <span v-if="deltaOf(row)" :class="deltaClass(deltaOf(row).value)"
                    style="font-size:12px">({{ deltaOf(row).text }})</span>
            </template>
          </el-table-column>
          <el-table-column label="标签" min-width="120">
            <template #default="{ row }"><span v-for="t in row.tags" :key="t.id" class="m-tag-item">{{ t.name }}</span></template>
          </el-table-column>
          <el-table-column label="" width="90" align="right">
            <template #default="{ row }">
              <el-button link size="small" @click="$router.push(`/items/${row.id}/edit`)">编辑</el-button>
              <el-button link size="small" type="danger" @click="delOne(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <div style="display:flex;justify-content:center;margin-top:14px">
        <el-pagination background layout="total, sizes, prev, pager, next"
                       :total="total" :page-sizes="[20, 60, 120, 200]"
                       v-model:page-size="filters.page_size" @size-change="onSizeChange"
                       v-model:current-page="filters.page" @current-change="load" />
      </div>

    <!-- 批量对话框 -->
    <el-dialog v-model="batchDialogVisible" :title="batchTitle" width="380px">
      <template v-if="batchDialog === 'tag'">
        <el-select v-model="batchTagIds" multiple placeholder="选择标签" style="width:100%">
          <el-option v-for="t in tags" :key="t.id" :value="t.id" :label="t.name" />
        </el-select>
      </template>
      <template v-else-if="batchDialog === 'category'">
        <CategoryTreeSelect v-model="batchCategoryId" />
      </template>
      <template v-else-if="batchDialog === 'location'">
        <LocationTreeSelect v-model="batchLocationId" />
      </template>
      <template v-else-if="batchDialog === 'delete'">
        <el-alert type="warning" :closable="false"
                  title="将删除所选物品及其全部子物品与记录，相关图片会进入图库待清理区。" />
      </template>
      <template #footer>
        <el-button @click="batchDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="runBatch">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Search, Plus } from '@element-plus/icons-vue'
import { api } from '../api'
import { STATUS_OPTIONS, STATUS_FILTER_OPTIONS, VIRTUAL_TYPE, confirmBox, deltaClass, fmtMoney, valueDelta } from '../constants'
import { useLoader } from '../composables/useLoader'
import StatusTag from '../components/StatusTag.vue'
import CategoryTreeSelect from '../components/CategoryTreeSelect.vue'
import LocationTreeSelect from '../components/LocationTreeSelect.vue'

const props = defineProps({ itemType: { type: String, default: 'physical' } })
const router = useRouter()
const tags = ref([])
const rows = ref([])
const total = ref(0)
const view = ref('card')
const selected = ref([])
const selectable = computed(() => true)
const selSet = computed(() => new Set(selected.value.map((r) => r.id)))

const pageLabel = computed(() => (props.itemType === 'virtual' ? '虚拟物品' : '实物物品'))
const addRoute = computed(() => (props.itemType === 'virtual' ? '/virtual/new' : '/items/new'))
const addLabel = computed(() => (props.itemType === 'virtual' ? '新增虚拟物品' : '新增实物'))

function priceText(it) {
  if (it.virtual_price) return `¥${it.virtual_price.value}${it.virtual_price.unit}`
  return fmtMoney(it.current_value ?? it.final_price)
}

// 当前价值相对最终价（初始价值）的涨跌：涨红跌绿，无变化不显示
function deltaOf(it) {
  return valueDelta(it.current_value, it.final_price)
}

const filters = reactive({
  keyword: '', status: '', category_id: null, location_id: null,
  tag_id: null, item_type: props.itemType, top: false, page: 1, page_size: 60,
})

watch(() => props.itemType, (v) => {
  filters.item_type = v
  filters.page = 1
  filters.category_id = null
  clearSel()  // 实物/虚拟列表复用组件，切换时清空已选，防止批量操作误作用于另一类型
  load()
})

const batchDialog = ref('')
const batchDialogVisible = ref(false)
const batchTagIds = ref([])
const batchCategoryId = ref(null)
const batchLocationId = ref(null)
const batchTitle = computed(() =>
  ({ tag: '批量打标签', category: '移动到分类', location: '移动到位置', delete: '确认删除' }[batchDialog.value] || ''))

const { run: runLoad } = useLoader({
  fetch: () => api.listItems({ ...filters, parent: filters.top ? 'top' : undefined }),
  apply: (data) => {
    rows.value = data.items
    total.value = data.total
  },
})

async function load() {
  return runLoad()
}

function search() {
  filters.page = 1  // 筛选变化回到第一页，避免结果集变小时看到空列表
  load()
}

function onSizeChange() {
  filters.page = 1
  load()
}

function goDetail(it) { router.push(`/items/${it.id}`) }

function toggleSel(id) {
  const i = selected.value.findIndex((r) => r.id === id)
  if (i >= 0) selected.value.splice(i, 1)
  else selected.value.push(rows.value.find((r) => r.id === id))
}
function clearSel() { selected.value = [] }

async function batchStatus(status) {
  const r = await api.batch({ ids: selIds(), action: 'status', status })
  if (r.skipped) {
    ElMessage.warning(`状态已更新 ${r.count} 项；${r.skipped} 项为子物品，状态随主物品管理已跳过`)
  } else {
    ElMessage.success('状态已更新（售出会同步子物品）')
  }
  clearSel(); load()
}

function selIds() { return selected.value.map((r) => r.id) }

async function runBatch() {
  const ids = selIds()
  const action = batchDialog.value
  if (action === 'tag') await api.batch({ ids, action, tag_ids: batchTagIds.value })
  else if (action === 'category') await api.batch({ ids, action, category_id: batchCategoryId.value })
  else if (action === 'location') await api.batch({ ids, action, location_id: batchLocationId.value })
  else if (action === 'delete') {
    if (!await confirmBox(`确认删除 ${ids.length} 项（含子物品）？`, '警告', { type: 'warning' })) return
    await api.batch({ ids, action: 'delete' })
  }
  batchDialogVisible.value = false
  ElMessage.success('批量操作完成')
  clearSel(); load()
}

async function delOne(row) {
  if (!await confirmBox(`删除「${row.name}」？其子物品与记录将一并删除。`, '警告', { type: 'warning' })) return
  await api.deleteItem(row.id)
  ElMessage.success('已删除')
  load()
}

onMounted(async () => {
  tags.value = await api.listTags()
  await load()
})
</script>

<style scoped>
.sel-ring { outline: 2px solid var(--el-color-primary); }
.m-item-card { position: relative; }
</style>
