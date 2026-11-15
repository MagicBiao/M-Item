<template>
  <div class="m-page cat-page">
    <!-- 左：分类树 -->
    <div class="m-card tree-card">
      <div class="m-title">
        <el-icon><FolderOpened /></el-icon> 分类树
        <el-button size="small" type="primary" :icon="Plus" style="margin-left:auto" @click="newNode(null)">新建</el-button>
      </div>
      <el-tree :data="tree" :props="{ label: 'name', children: 'children' }" node-key="id"
               highlight-current :expand-on-click-node="false" default-expand-all class="cat-tree"
               @current-change="(n) => select(n)">
        <template #default="{ data }">
          <span class="m-flex" style="gap:6px;width:100%">
            <el-icon v-if="data.icon"><component :is="data.icon" /></el-icon>
            <img v-else-if="data.icon_image_url" :src="data.icon_image_url"
                 style="width:16px;height:16px;border-radius:4px;object-fit:cover" />
            {{ data.name }}
            <span class="m-sub" style="margin-left:auto">{{ data.item_count || '' }}</span>
          </span>
        </template>
      </el-tree>
      <el-empty v-if="!tree.length" description="还没有分类" :image-size="60" />
    </div>

    <!-- 右：编辑 -->
    <div class="m-card m-card-pad edit-card">
      <template v-if="form.id || creating">
        <div class="m-title">{{ creating ? '新建分类' : '编辑分类' }}</div>
        <el-form :model="form" label-width="90px" style="max-width:460px">
          <el-form-item label="名称" required>
            <el-input v-model="form.name" maxlength="100" />
          </el-form-item>
          <el-form-item label="上级分类">
            <el-tree-select :model-value="form.parent_id" :data="parentOptions"
                            :props="{ label: 'name', children: 'children' }"
                            node-key="id" check-strictly clearable :render-after-expand="false"
                            style="width:100%" @update:model-value="form.parent_id = $event">
              <template #default="{ data }">{{ data.name }}</template>
            </el-tree-select>
            <div class="m-sub" style="width:100%">分类为树状唯一归属：物品只能属于一个分类</div>
          </el-form-item>
          <el-form-item label="图标">
            <div class="m-flex">
              <div class="icon-preview">
                <img v-if="form.icon_image_url" :src="form.icon_image_url" />
                <el-icon v-else-if="form.icon" :size="20"><component :is="form.icon" /></el-icon>
                <span v-else class="m-sub">无</span>
              </div>
              <el-button size="small" @click="iconVisible = true">选择图标</el-button>
              <el-button v-if="form.icon || form.icon_image_id" size="small" text @click="form.icon = null; form.icon_image_id = null; form.icon_image_url = null">清除</el-button>
            </div>
            <div class="m-sub" style="width:100%">可选内置图标，或上传图片自动裁成 256px 方形 WebP 统一处理</div>
          </el-form-item>
          <el-form-item label="排序">
            <el-input-number v-model="form.sort_order" :min="0" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" @click="save">保存</el-button>
            <el-button v-if="!creating" type="danger" plain @click="del">删除</el-button>
          </el-form-item>
        </el-form>
      </template>
      <el-empty v-else description="从左侧选择分类，或新建一个" :image-size="80" />
    </div>

    <!-- 图标选择器 -->
    <el-dialog v-model="iconVisible" title="选择图标" width="480px">
      <el-tabs>
        <el-tab-pane label="内置图标">
          <div class="icon-grid">
            <div v-for="name in ICONS" :key="name" class="icon-cell"
                 :class="{ active: form.icon === name }" @click="pickIcon(name)">
              <el-icon :size="20"><component :is="name" /></el-icon>
            </div>
          </div>
        </el-tab-pane>
        <el-tab-pane label="上传图标">
          <ImageUploader :model-value="iconUploads" mode="icon" hint="上传方形图标"
                         accept="image/*" @update:model-value="pickUpload" />
          <div class="m-sub" style="margin-top:8px">上传后自动居中裁切为 256×256 WebP，全站统一清晰度和大小</div>
        </el-tab-pane>
      </el-tabs>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { api } from '../api'
import { confirmBox } from '../constants'
import ImageUploader from '../components/ImageUploader.vue'

const ICONS = [
  'Monitor', 'Cpu', 'Mouse', 'Headset', 'Iphone', 'Cellphone', 'Camera', 'VideoCamera',
  'Printer', 'Box', 'Present', 'Suitcase', 'Umbrella', 'Football', 'Basketball',
  'Baseball', 'Trophy', 'Medal', 'Coffee', 'CoffeeCup', 'Watch', 'Clock', 'Notebook',
  'Document', 'Collection', 'Coin', 'Money', 'Wallet', 'CreditCard', 'ShoppingBag',
  'ShoppingCart', 'Goods', 'Brush', 'Scissor', 'FirstAidKit', 'House',
  'OfficeBuilding', 'Shop', 'Van', 'Bicycle', 'Film', 'VideoPlay',
  'Key', 'Lock', 'MagicStick', 'Bell', 'AlarmClock', 'Timer', 'Calendar',
  'IceCream', 'Watermelon', 'Cherry', 'Apple', 'Burger', 'Fries', 'Dish',
  'ForkSpoon', 'Grape', 'Pear', 'Orange', 'Sugar', 'Lollipop',
]

const tree = ref([])
const creating = ref(false)
const form = reactive({
  id: null, name: '', parent_id: null, icon: null,
  icon_image_id: null, icon_image_url: null, sort_order: 0,
})
const iconVisible = ref(false)
const iconUploads = ref([])

const parentOptions = computed(() => {
  const exclude = (nodes) => nodes.filter((n) => n.id !== form.id).map((n) => ({
    ...n, children: exclude(n.children || []),
  }))
  return exclude(tree.value)
})

async function load() { tree.value = await api.categoryTree() }

function select(node) {
  creating.value = false
  Object.assign(form, {
    id: node.id, name: node.name, parent_id: node.parent_id,
    icon: node.icon, icon_image_id: node.icon_image_id,
    icon_image_url: node.icon_image_url, sort_order: node.sort_order,
  })
}

function newNode(parentId) {
  creating.value = true
  Object.assign(form, {
    id: null, name: '', parent_id: parentId, icon: null,
    icon_image_id: null, icon_image_url: null, sort_order: 0,
  })
}

function pickIcon(name) {
  form.icon = name
  form.icon_image_id = null
  form.icon_image_url = null
  iconVisible.value = false
}

function pickUpload(list) {
  const last = list[list.length - 1]
  if (last) {
    form.icon = null
    form.icon_image_id = last.id
    form.icon_image_url = last.url
    iconVisible.value = false
  }
}

async function save() {
  if (!form.name.trim()) return ElMessage.warning('请填写名称')
  const data = {
    name: form.name, parent_id: form.parent_id, icon: form.icon,
    icon_image_id: form.icon_image_id, sort_order: form.sort_order,
  }
  if (creating.value) await api.createCategory(data)
  else await api.updateCategory(form.id, data)
  ElMessage.success('已保存')
  creating.value = false
  load()
}

async function del() {
  if (!await confirmBox(`删除分类「${form.name}」？（分类下需无物品和子分类）`, '确认', { type: 'warning' })) return
  await api.deleteCategory(form.id)
  ElMessage.success('已删除')
  Object.assign(form, { id: null })
  load()
}

onMounted(load)
</script>

<style scoped>
.cat-page { display: flex; gap: 14px; max-width: 1100px; min-height: 100%; }
.cat-page > .m-card { margin-top: 0; } /* 抵消全局相邻卡片边距，左右面板等高 */
.tree-card {
  width: 300px; flex-shrink: 0; padding: 14px;
  display: flex; flex-direction: column;
}
.cat-tree { flex: 1; min-height: 0; overflow: auto; background: transparent; }
.edit-card { flex: 1; min-width: 0; }
.icon-preview {
  width: 44px; height: 44px; border-radius: 10px;
  border: 1px solid var(--m-border); background: var(--m-bg);
  display: flex; align-items: center; justify-content: center;
  margin-right: 10px; overflow: hidden;
}
.icon-preview img { width: 100%; height: 100%; object-fit: cover; }
.icon-grid { display: grid; grid-template-columns: repeat(8, 1fr); gap: 6px; }
.icon-cell {
  height: 44px; border-radius: 8px; border: 1px solid var(--m-border);
  display: flex; align-items: center; justify-content: center; cursor: pointer;
  color: var(--m-text);
}
.icon-cell:hover { border-color: var(--el-color-primary); color: var(--el-color-primary); }
.icon-cell.active { background: var(--el-color-primary); color: #fff; border-color: var(--el-color-primary); }
</style>
