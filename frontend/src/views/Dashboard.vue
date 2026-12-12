<template>
  <div class="m-page" v-if="d">
    <!-- 统计卡 -->
    <div class="stat-row">
      <div class="m-card stat-card">
        <div class="m-sub">在用</div>
        <div class="stat-num" style="color:var(--el-color-success)">{{ d.status_counts.in_use }}</div>
      </div>
      <div class="m-card stat-card">
        <div class="m-sub">闲置</div>
        <div class="stat-num" style="color:var(--m-text2)">{{ d.status_counts.idle }}</div>
        <div class="m-sub" style="font-size:11px">子物品 {{ d.status_counts.child || 0 }}</div>
      </div>
      <div class="m-card stat-card">
        <div class="stat-label">
          物品价值
          <el-tooltip placement="top" effect="dark">
            <template #content>
              当前持有的实物（未售出、未报废）价值合计。<br />
              价值取每个物品最后一条价值记录的价格，<br />
              没有记录时取最终价（价格 − 优惠 − 返利 + 到付运费）。
            </template>
            <el-icon class="q"><QuestionFilled /></el-icon>
          </el-tooltip>
        </div>
        <div class="stat-num">{{ fmtMoney(d.asset_value) }}</div>
      </div>
      <div class="m-card stat-card">
        <div class="stat-label">
          虚拟物品
          <el-tooltip placement="top" effect="dark">
            <template #content>
              全部虚拟物品的当前价值合计：<br />
              取每个物品最新一条价值记录的价格；<br />
              没有记录时取最终价，单次/包月/包年回落到充值汇总的总成本。
            </template>
            <el-icon class="q"><QuestionFilled /></el-icon>
          </el-tooltip>
        </div>
        <div class="stat-num" style="color:var(--el-color-primary)">{{ fmtMoney(d.virtual_value) }}</div>
      </div>
      <div class="m-card stat-card m-hide-mobile">
        <div class="stat-label">
          售出金额
          <el-tooltip placement="top" effect="dark">
            <template #content>
              当前处于"售出"状态物品的最新价值合计。<br />
              价值取每个物品最后一条价值记录的价格，<br />
              没有记录时取最终价（初始价值）。
            </template>
            <el-icon class="q"><QuestionFilled /></el-icon>
          </el-tooltip>
        </div>
        <div class="stat-num" style="font-size:20px;color:var(--el-color-success)">{{ fmtMoney(d.sold_value) }}</div>
      </div>
    </div>

    <!-- 栏目卡片：一行三项，可拖动排序 -->
    <div class="dash-grid3">
      <template v-for="(key, i) in order" :key="key">
        <div class="m-card m-card-pad dash-card" draggable="true"
             :class="{ dragging: dragIdx === i, dragover: overIdx === i && dragIdx !== i }"
             @dragstart="onDragStart(i, $event)" @dragover.prevent="overIdx = i"
             @dragleave="overIdx === i && (overIdx = -1)"
             @drop.prevent="onDrop(i)" @dragend="dragIdx = -1; overIdx = -1">

          <!-- 最新物品 -->
          <template v-if="key === 'latest'">
            <div class="m-title">
              <el-icon><Clock /></el-icon> 最新物品
              <div style="flex:1" />
              <el-button link type="primary" @click="$router.push('/items')">全部物品 →</el-button>
              <el-icon class="grip" title="拖动调整顺序"><Rank /></el-icon>
            </div>
            <div v-for="it in d.latest_items" :key="it.id" class="sub-row"
                 @click="$router.push(`/items/${it.id}`)">
              <img v-if="it.thumb_url" :src="it.thumb_url" class="m-thumb" style="width:40px;height:40px" />
              <div v-else class="m-empty-pic" style="width:40px;height:40px"><el-icon><Box /></el-icon></div>
              <div style="flex:1;min-width:0">
                <b class="ellipsis">{{ it.name }}</b>
                <div class="m-sub ellipsis">{{ it.category_name || '未分类' }} · 编辑于 {{ (it.updated_at || '').slice(0, 10) }}</div>
              </div>
              <StatusTag :status="it.status" />
            </div>
            <el-empty v-if="!d.latest_items.length" description="还没有实物物品" :image-size="60" />
          </template>

          <!-- 物品价值排行 -->
          <template v-else-if="key === 'rank'">
            <div class="m-title">
              <el-icon><Trophy /></el-icon> 物品价值排行
              <div style="flex:1" />
              <el-icon class="grip" title="拖动调整顺序"><Rank /></el-icon>
            </div>
            <div v-for="(it, idx) in d.top_items" :key="it.id" class="sub-row"
                 @click="$router.push(`/items/${it.id}`)">
              <div class="rank" :class="'rank-' + (idx + 1)">{{ idx + 1 }}</div>
              <img v-if="it.thumb_url" :src="it.thumb_url" class="m-thumb" style="width:40px;height:40px" />
              <div v-else class="m-empty-pic" style="width:40px;height:40px"><el-icon><Box /></el-icon></div>
              <div style="flex:1;min-width:0"><b class="ellipsis">{{ it.name }}</b></div>
              <StatusTag :status="it.status" />
              <span class="m-mono" style="font-weight:700">
                {{ fmtMoney(it.value) }}
                <span v-if="it.delta" :class="deltaClass(it.delta)" style="font-size:12px">
                  ({{ it.delta > 0 ? `+${it.delta}` : it.delta }})
                </span>
              </span>
            </div>
            <el-empty v-if="!d.top_items.length" description="暂无数据" :image-size="60" />
          </template>

          <!-- 分类价值 -->
          <template v-else-if="key === 'category'">
            <div class="m-title">
              分类价值排行
              <div style="flex:1" />
              <el-icon class="grip" title="拖动调整顺序"><Rank /></el-icon>
            </div>
            <div :ref="setCatRef" style="height:240px" />
          </template>

          <!-- 续费提醒 -->
          <template v-else-if="key === 'renew'">
            <div class="m-title">
              <el-icon><Timer /></el-icon> 续费提醒
              <el-tag size="small" type="warning" v-if="d.subscriptions.length">{{ d.subscriptions.length }}</el-tag>
              <div style="flex:1" />
              <el-icon class="grip" title="拖动调整顺序"><Rank /></el-icon>
            </div>
        <div v-for="s in d.subscriptions" :key="s.id" class="sub-row" @click="$router.push(`/items/${s.id}`)">
          <div style="flex:1;min-width:0">
            <b>{{ s.name }}</b>
            <div class="m-sub">{{ subLabel(s) }} · 累计 {{ fmtMoney(s.total_cost) }}</div>
          </div>
          <el-tag size="small" :type="s.days_left <= 7 ? 'danger' : s.days_left <= 30 ? 'warning' : 'info'">
            {{ subTagText(s) }}
          </el-tag>
        </div>
            <el-empty v-if="!d.subscriptions.length" description="没有在用状态的单次/包月/包年虚拟物品" :image-size="60" />
          </template>

          <!-- 最近动态 -->
          <template v-else-if="key === 'activity'">
            <div class="m-title">
              <el-icon><Bell /></el-icon> 最近动态
              <div style="flex:1" />
              <el-icon class="grip" title="拖动调整顺序"><Rank /></el-icon>
            </div>
            <div v-for="u in d.recent_usage" :key="u.id" class="sub-row" @click="$router.push(`/items/${u.item_id}`)">
              <div style="flex:1;min-width:0">
                <b class="ellipsis">{{ u.item_name }}</b>
                <span class="m-sub" style="margin-left:6px">
                  <template v-if="u.action === 'status_change'">
                    {{ STATUS[u.from_status]?.label || '—' }} → {{ STATUS[u.to_status]?.label }}
                  </template>
                  <template v-else>使用次数 {{ u.count_delta > 0 ? `+${u.count_delta}` : u.count_delta }}</template>
                </span>
              </div>
              <span class="m-sub">{{ u.display_date }}</span>
            </div>
            <el-empty v-if="!d.recent_usage.length" description="暂无动态" :image-size="60" />
          </template>

          <!-- 待办速览 -->
          <template v-else-if="key === 'todo'">
            <div class="m-title">
              <el-icon><List /></el-icon> 待办速览
              <el-tag size="small" type="primary" v-if="d.open_todos">{{ d.open_todos }}</el-tag>
              <div style="flex:1" />
              <el-button link type="primary" @click="$router.push('/todos')">全部待办 →</el-button>
              <el-icon class="grip" title="拖动调整顺序"><Rank /></el-icon>
            </div>
            <div v-for="t in d.todo_sample" :key="t.id" class="sub-row" @click="$router.push('/todos')">
              <div style="flex:1;min-width:0" class="ellipsis">{{ t.title }}</div>
              <el-icon style="color:var(--m-text2)"><ArrowRight /></el-icon>
            </div>
            <div v-if="!d.todo_sample.length" class="m-sub">没有待办，享受生活吧</div>
          </template>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts/core'
import { BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { api } from '../api'
import { STATUS, deltaClass, fmtMoney } from '../constants'
import StatusTag from '../components/StatusTag.vue'

// echarts 按需注册（分类价值柱状图只用到这些模块）
echarts.use([BarChart, GridComponent, TooltipComponent, CanvasRenderer])

const DEFAULT_ORDER = ['latest', 'rank', 'category', 'renew', 'activity', 'todo']
const d = ref(null)
const order = ref([...DEFAULT_ORDER])
const dragIdx = ref(-1)
const overIdx = ref(-1)
let chart = null
let catEl = null
function setCatRef(el) { catEl = el }  // v-for 内的 ref 需用函数式获取元素

async function loadOrder() {
  // 服务端保存的顺序优先（dashboard.card_order 存在 settings 表），其次本地缓存
  let saved = null
  try {
    const s = await api.getSettings()
    saved = s?.dashboard?.card_order
  } catch { /* 未登录等场景忽略 */ }
  if (!Array.isArray(saved) || !saved.length) {
    try { saved = JSON.parse(localStorage.getItem('mitem_dash_order') || 'null') } catch { saved = null }
  }
  if (Array.isArray(saved)) {
    // 以保存的顺序为准，补充后续新增的卡片 key
    const valid = saved.filter((k) => DEFAULT_ORDER.includes(k))
    for (const k of DEFAULT_ORDER) if (!valid.includes(k)) valid.push(k)
    return valid
  }
  return [...DEFAULT_ORDER]
}

function saveOrder(arr) {
  localStorage.setItem('mitem_dash_order', JSON.stringify(arr))
  api.putSettings({ dashboard: { card_order: arr } }).catch(() => {})
}

function onDragStart(i, e) {
  dragIdx.value = i
  if (e.dataTransfer) e.dataTransfer.effectAllowed = 'move'
}

function onDrop(i) {
  if (dragIdx.value < 0 || dragIdx.value === i) return
  const arr = [...order.value]
  const [moved] = arr.splice(dragIdx.value, 1)
  arr.splice(i, 0, moved)
  order.value = arr
  dragIdx.value = -1
  overIdx.value = -1
  saveOrder(arr)
  nextTick(() => chart?.resize())  // 分类价值图表随卡片移动后重算尺寸
}

onMounted(async () => {
  d.value = await api.dashboard()
  order.value = await loadOrder()
  await nextTick()  // 等卡片渲染完成后再初始化图表
  if (!catEl) return
  chart = echarts.init(catEl)
  const cats = [...d.value.top_categories]
  chart.setOption({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' },
               valueFormatter: (v) => `¥${fmtK(v)}` },
    grid: { left: 8, right: 8, top: 26, bottom: 4, containLabel: true },
    xAxis: {
      type: 'category', data: cats.map((c) => c.name), axisTick: { show: false },
      axisLabel: { interval: 0, rotate: 28, fontSize: 11, hideOverlap: true },
    },
    yAxis: {
      type: 'value',
      axisLabel: { formatter: (v) => fmtK(v) },
      splitLine: { lineStyle: { opacity: 0.3 } },
    },
    series: [{
      type: 'bar', barMaxWidth: 26,
      itemStyle: { borderRadius: [6, 6, 0, 0], color: '#4F6EF2' },
      data: cats.map((c) => c.value),
      label: { show: true, position: 'top', fontSize: 11, color: '#8a9099',
               formatter: (p) => `¥${fmtK(p.value)}` },
    }],
  })
  window.addEventListener('resize', onResize)
})

function onResize() { chart?.resize() }
onBeforeUnmount(() => { window.removeEventListener('resize', onResize); chart?.dispose() })

function subLabel(s) {
  return { onetime: '单次 · 到期提醒', monthly: '包月 · 每月提醒', yearly: '包年 · 每年提醒' }[s.kind] || '提醒'
}

function subTagText(s) {
  const d = s.days_left
  const pre = s.kind === 'onetime' ? '到期' : '续费'
  return d < 0 ? `已过期 ${-d} 天` : `${d} 天后${pre}`
}

// 金额缩写：1000 以上以 k 计（5k / 10k / 22.8k）
function fmtK(v) {
  const n = Number(v)
  if (!isFinite(n)) return String(v)
  if (Math.abs(n) >= 1000) {
    const k = n / 1000
    const s = Math.abs(k) >= 100 ? Math.round(k) : Math.round(k * 10) / 10
    return `${s}k`
  }
  return `${n}`
}
</script>

<style scoped>
.stat-row { display: flex; gap: 14px; flex-wrap: wrap; margin-bottom: 14px; }
.stat-row > .m-card, .dash-grid3 > .m-card { margin-top: 0; } /* 抵消全局相邻卡片边距，保证网格对齐 */
.stat-card { flex: 1; min-width: 130px; padding: 16px 18px; }
.stat-label { display: flex; align-items: center; gap: 4px; }
.stat-label .q { margin-left: auto; cursor: help; color: var(--m-text2); font-size: 14px; }
.stat-label .q:hover { color: var(--el-color-primary); }
.stat-num { font-size: 24px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }
.dash-grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-bottom: 14px; }
.dash-card { min-width: 0; }
.dash-card.dragging { opacity: 0.45; }
.dash-card.dragover { outline: 2px dashed var(--el-color-primary); outline-offset: 2px; }
.grip { cursor: grab; color: var(--m-text2); margin-left: 4px; }
.grip:active { cursor: grabbing; color: var(--el-color-primary); }
.sub-row {
  display: flex; align-items: center; gap: 10px;
  padding: 9px 2px; border-bottom: 1px solid var(--m-border); cursor: pointer;
}
.sub-row:last-child { border-bottom: none; }
.ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rank {
  width: 22px; height: 22px; border-radius: 6px; flex-shrink: 0;
  background: var(--m-bg); color: var(--m-text2);
  display: flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 700;
}
.rank-1 { background: #f6c344; color: #fff; }
.rank-2 { background: #aeb8c4; color: #fff; }
.rank-3 { background: #d9a06b; color: #fff; }
@media (max-width: 1180px) { .dash-grid3 { grid-template-columns: repeat(2, 1fr); } }
@media (max-width: 860px) { .dash-grid3 { grid-template-columns: 1fr; } }
</style>
