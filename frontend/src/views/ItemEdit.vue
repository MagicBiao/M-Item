<template>
  <div class="m-page" style="max-width:860px">
    <div class="m-toolbar">
      <el-button text :icon="ArrowLeft" @click="$router.back()">返回</el-button>
      <h3 style="margin:0">{{ pageTitle }}</h3>
    </div>

    <el-form :model="form" label-width="96px" class="m-card m-card-pad" style="margin-bottom:14px">
      <div class="m-title"><el-icon><Box /></el-icon> 基本信息</div>
      <el-form-item label="名称" required>
        <el-input v-model="form.name" placeholder="如：MacBook Pro 2023" maxlength="200" />
      </el-form-item>
      <el-form-item v-if="isEdit" label="类型">
        <el-radio-group v-model="form.item_type" disabled>
          <el-radio-button value="physical">实物</el-radio-button>
          <el-radio-button value="virtual">虚拟物品</el-radio-button>
        </el-radio-group>
      </el-form-item>
      <el-form-item v-if="form.item_type === 'virtual'" label="虚拟类型">
        <el-radio-group v-model="form.virtual_type" @change="onVTypeChange">
          <el-radio-button value="permanent">永久</el-radio-button>
          <el-radio-button value="onetime">单次</el-radio-button>
          <el-radio-button value="monthly">包月</el-radio-button>
          <el-radio-button value="yearly">包年</el-radio-button>
        </el-radio-group>
        <div class="m-sub" style="margin-top:4px;width:100%">
          永久：一次购买终身使用；单次：按到期日期提醒；包月：按购买日期每月提醒；包年：按购买日期每年提醒
        </div>
      </el-form-item>
      <el-form-item label="分类">
        <CategoryTreeSelect v-model="form.category_id" />
      </el-form-item>
      <el-form-item label="标签">
        <div class="tag-bubbles">
          <button v-for="t in visibleTags" :key="t.id" type="button"
                  class="tag-bubble" :style="bubbleStyle(t)"
                  @click="toggleTag(t)">{{ t.name }}</button>
          <button type="button" class="tag-bubble add-bubble" title="快速添加标签"
                  @click="quickAddTag">
            <el-icon><Plus /></el-icon> 新标签
          </button>
        </div>
      </el-form-item>
      <el-form-item label="存放位置">
        <LocationTreeSelect v-model="form.location_id" />
        <div class="m-sub" style="width:100%" v-if="form.item_type === 'virtual'">虚拟物品可不填位置</div>
      </el-form-item>
    </el-form>

    <el-form :model="form" label-width="96px" class="m-card m-card-pad" style="margin-bottom:14px">
      <div class="m-title"><el-icon><Coin /></el-icon> 价格与计价</div>
      <el-form-item label="购买日期">
        <el-date-picker v-model="form.purchase_date" type="date" value-format="YYYY-MM-DD" style="width:100%" />
      </el-form-item>
      <el-form-item label="购买价格">
        <el-input-number v-model="form.purchase_price" :min="0" :precision="2" style="width:100%" />
        <div class="m-sub" style="width:100%">精确的到手价可在详情页添加"购买记录"（含优惠/返利/e卡/运费），以购买记录为准</div>
      </el-form-item>
      <el-form-item label="计价方式">
        <el-radio-group v-model="form.pricing_method">
          <el-radio-button value="none">不计算</el-radio-button>
          <el-radio-button value="daily">按日均</el-radio-button>
          <el-radio-button value="per_use">按次</el-radio-button>
        </el-radio-group>
        <div class="m-sub" style="width:100%;margin-top:4px">
          按日均：从购入日计算到不可用为止的平均每天成本；按次：配合使用记录计算平均每次成本
        </div>
      </el-form-item>
      <el-form-item label="保修期至">
        <el-date-picker v-model="form.warranty_end" type="date" value-format="YYYY-MM-DD" style="width:100%" />
      </el-form-item>
      <el-form-item label="SN 码">
        <el-input v-model="form.sn_code" placeholder="序列号 / 激活码，可留空" />
      </el-form-item>
    </el-form>

    <el-form v-if="form.item_type === 'virtual' && ['onetime', 'monthly', 'yearly'].includes(form.virtual_type)"
             :model="form" label-width="96px" class="m-card m-card-pad" style="margin-bottom:14px">
      <div class="m-title">
        <el-icon><Timer /></el-icon>
        {{ form.virtual_type === 'onetime' ? '到期提醒' : form.virtual_type === 'monthly' ? '续费提醒（每月）' : '续费提醒（每年）' }}
      </div>
      <el-form-item :label="form.virtual_type === 'onetime' ? '到期日期' : '开始日期'">
        <el-date-picker v-model="form.renew_start_date" type="date" value-format="YYYY-MM-DD" style="width:100%" />
        <div class="m-sub" style="width:100%" v-if="form.virtual_type === 'onetime'">到期前会在总览页提醒（含过期提示）</div>
        <div class="m-sub" style="width:100%" v-else-if="form.virtual_type === 'monthly'">每月按此日期提醒；留空则使用上方购买日期</div>
        <div class="m-sub" style="width:100%" v-else>每年按此日期提醒；留空则使用上方购买日期</div>
      </el-form-item>
    </el-form>

    <el-form :model="form" label-width="96px" class="m-card m-card-pad">
      <div class="m-title"><el-icon><EditPen /></el-icon> 备注</div>
      <el-form-item label-width="0">
        <el-input v-model="form.notes" type="textarea" :rows="4"
                  placeholder="购买渠道备注、注意事项、配件清单…" />
      </el-form-item>
    </el-form>

    <div style="display:flex;gap:10px;margin-top:16px">
      <el-button type="primary" size="large" style="flex:1" :loading="saving" @click="save">保存</el-button>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowLeft } from '@element-plus/icons-vue'
import { api } from '../api'
import CategoryTreeSelect from '../components/CategoryTreeSelect.vue'
import LocationTreeSelect from '../components/LocationTreeSelect.vue'

const route = useRoute()
const router = useRouter()
const props = defineProps({ itemType: { type: String, default: '' } })
const isEdit = computed(() => !!route.params.id)
const pageTitle = computed(() => {
  if (isEdit.value) return '编辑物品'
  return form.item_type === 'virtual' ? '新增虚拟物品' : '新增实物'
})
const saving = ref(false)
const tags = ref([])
const visibleTags = computed(() => tags.value.filter((t) => !t.is_hidden))

const form = reactive({
  name: '', item_type: props.itemType || 'physical',
  virtual_type: props.itemType === 'virtual' ? 'permanent' : null,
  category_id: Number(route.query.category_id) || null,
  location_id: null, tag_ids: [],
  purchase_date: null, purchase_price: null, pricing_method: 'none',
  warranty_end: null, sn_code: '', notes: '',
  auto_renew: false, renew_cycle: null, renew_start_date: null, total_cost: 0,
})

function onVTypeChange(v) {
  if (v === 'monthly' || v === 'yearly') {
    form.renew_cycle = v === 'monthly' ? 'month' : 'year'
    form.auto_renew = false
    if (!form.renew_start_date && form.purchase_date) form.renew_start_date = form.purchase_date
  } else if (v === 'onetime') {
    form.renew_cycle = null
    form.auto_renew = false
  }
}

onMounted(async () => {
  tags.value = await api.listTags()
  if (isEdit.value) {
    const full = await api.getItemFull(Number(route.params.id))
    Object.assign(form, {
      ...full.item,
      tag_ids: full.tags.map((t) => t.id),
      notes: full.item.notes || '',
      sn_code: full.item.sn_code || '',
    })
  }
})

function toggleTag(t) {
  const i = form.tag_ids.indexOf(t.id)
  if (i >= 0) form.tag_ids.splice(i, 1)
  else form.tag_ids.push(t.id)
}

function bubbleStyle(t) {
  const color = t.color || '#8a9099'
  if (form.tag_ids.includes(t.id)) {
    return { background: color, borderColor: color, color: '#fff' }
  }
  return { color, borderColor: `${color}66` }
}

async function quickAddTag() {
  try {
    const { value } = await ElMessageBox.prompt('输入新标签名称', '快速添加标签', {
      inputPattern: /\S+/, inputErrorMessage: '名称不能为空', confirmButtonText: '添加',
    })
    const name = value.trim()
    let tag = tags.value.find((t) => t.name === name)
    if (!tag) {
      const r = await api.createTag({ name })
      tag = { id: r.id, name, is_hidden: false, color: null }
      tags.value.push(tag)
    }
    if (!form.tag_ids.includes(tag.id)) form.tag_ids.push(tag.id)
  } catch { /* 取消 */ }
}

async function save() {
  if (!form.name.trim()) return ElMessage.warning('请填写名称')
  saving.value = true
  try {
    const data = { ...form }
    if (data.item_type !== 'virtual') { data.virtual_type = null; data.auto_renew = false }
    if (isEdit.value) {
      await api.updateItem(Number(route.params.id), data)
      ElMessage.success('已保存')
      router.push(`/items/${route.params.id}`)
    } else {
      const r = await api.createItem(data, route.query.parent_id ? Number(route.query.parent_id) : undefined)
      ElMessage.success(route.query.parent_id ? '子物品已创建' : '物品已创建')
      router.push(`/items/${r.id}`)
    }
  } finally { saving.value = false }
}
</script>

<style scoped>
.tag-bubbles { display: flex; flex-wrap: wrap; gap: 8px; width: 100%; }
.tag-bubble {
  border: 1px solid var(--m-border);
  border-radius: 999px;
  background: var(--m-card);
  padding: 4px 14px;
  font-size: 13px;
  line-height: 1.5;
  cursor: pointer;
  color: var(--m-text);
  transition: transform 0.12s, box-shadow 0.12s;
}
.tag-bubble:hover { transform: translateY(-1px); box-shadow: var(--m-shadow); }
.add-bubble {
  border-style: dashed;
  color: var(--m-text2);
  display: inline-flex; align-items: center; gap: 3px;
  padding: 4px 10px;
}
.add-bubble:hover { color: var(--el-color-primary); border-color: var(--el-color-primary); }
</style>
