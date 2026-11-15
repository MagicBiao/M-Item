<template>
  <div class="m-page loc-page">
    <!-- 左：位置树 -->
    <div class="m-card tree-card">
      <div class="m-title">
        <el-icon><Location /></el-icon> 位置树
        <el-button size="small" type="primary" :icon="Plus" style="margin-left:auto" @click="newNode(null)">新建</el-button>
      </div>
      <el-tree :data="tree" :props="{ label: 'name', children: 'children' }" node-key="id"
               highlight-current :expand-on-click-node="false" default-expand-all class="loc-tree"
               @current-change="(n) => select(n)">
        <template #default="{ data }">
          <span class="m-flex" style="gap:6px;width:100%">
            <img v-if="data.image_url" :src="data.image_url"
                 style="width:16px;height:16px;border-radius:4px;object-fit:cover" />
            <el-tag v-if="data.code" size="small" effect="plain">{{ data.code }}</el-tag>
            {{ data.name }}
            <span class="m-sub" style="margin-left:auto">{{ data.item_count || '' }}</span>
          </span>
        </template>
      </el-tree>
      <el-empty v-if="!tree.length" description="还没有位置，先建一个「家」吧" :image-size="60" />
    </div>

    <!-- 右：编辑 -->
    <div class="m-card m-card-pad edit-card">
      <template v-if="form.id || creating">
        <div class="m-title">{{ creating ? '新建位置' : '编辑位置' }}</div>
        <el-form :model="form" label-width="90px" style="max-width:480px">
          <el-form-item label="名称" required>
            <el-input v-model="form.name" placeholder="如：书房 / 货架1 / 第一排 / 盒子3" maxlength="100" />
          </el-form-item>
          <el-form-item label="上级位置">
            <el-tree-select :model-value="form.parent_id" :data="parentOptions"
                            :props="{ label: 'name', children: 'children' }"
                            node-key="id" check-strictly clearable :render-after-expand="false"
                            style="width:100%" @update:model-value="form.parent_id = $event" />
          </el-form-item>
          <el-form-item label="唯一编号">
            <el-input v-model="form.code" placeholder="留空自动按层级生成，如 2-2-10-1" />
          </el-form-item>
          <el-form-item label="位置图片">
            <el-upload v-if="!form.image_url" :show-file-list="false" :http-request="uploadImage"
                       accept="image/*" :disabled="uploading" class="loc-upload">
              <div class="loc-empty">
                <el-icon :size="26"><Camera /></el-icon>
                <div style="font-weight:600">{{ uploading ? '上传中…' : '上传位置图片' }}</div>
                <div class="m-sub">拍张照，以后找东西更快</div>
              </div>
            </el-upload>
            <div v-else class="loc-preview">
              <el-image :src="form.image_url" fit="cover" class="loc-img"
                        :preview-src-list="[form.image_url]" preview-teleported />
              <div class="loc-ops">
                <el-upload :show-file-list="false" :http-request="uploadImage"
                           accept="image/*" :disabled="uploading">
                  <el-button circle size="small" type="primary" title="更换图片">
                    <el-icon><Refresh /></el-icon>
                  </el-button>
                </el-upload>
                <el-button circle size="small" type="danger" title="移除图片" @click="removeImage">
                  <el-icon><Delete /></el-icon>
                </el-button>
              </div>
              <div class="loc-tip">悬停可更换 / 移除，点击图片可放大</div>
            </div>
          </el-form-item>
          <el-form-item label="排序"><el-input-number v-model="form.sort_order" :min="0" /></el-form-item>
          <el-form-item>
            <el-button type="primary" @click="save">保存</el-button>
            <el-button v-if="!creating" type="danger" plain @click="del">删除</el-button>
          </el-form-item>
        </el-form>
      </template>
      <el-empty v-else description="从左侧选择位置，或新建一个" :image-size="80" />
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { api } from '../api'
import { confirmBox } from '../constants'

const tree = ref([])
const creating = ref(false)
const uploading = ref(false)
const form = reactive({
  id: null, name: '', parent_id: null, code: '',
  image_id: null, image_url: null, sort_order: 0,
})

const parentOptions = computed(() => {
  const exclude = (nodes) => nodes.filter((n) => n.id !== form.id).map((n) => ({
    ...n, children: exclude(n.children || []),
  }))
  return exclude(tree.value)
})

async function load() { tree.value = await api.locationTree() }

function select(node) {
  creating.value = false
  Object.assign(form, {
    id: node.id, name: node.name, parent_id: node.parent_id, code: node.code || '',
    image_id: node.image_id, image_url: node.image_url, sort_order: node.sort_order,
  })
}

function newNode(parentId) {
  creating.value = true
  Object.assign(form, {
    id: null, name: '', parent_id: parentId, code: '',
    image_id: null, image_url: null, sort_order: 0,
  })
}

async function uploadImage({ file }) {
  uploading.value = true
  try {
    const [img] = await api.uploadImages([file])
    form.image_id = img.id
    form.image_url = img.url
  } catch { /* 拦截器已提示 */ }
  finally { uploading.value = false }
}

function removeImage() {
  form.image_id = null
  form.image_url = null
}

async function save() {
  if (!form.name.trim()) return ElMessage.warning('请填写名称')
  const data = {
    name: form.name, parent_id: form.parent_id,
    code: form.code || null, image_id: form.image_id, sort_order: form.sort_order,
  }
  if (creating.value) await api.createLocation(data)
  else await api.updateLocation(form.id, data)
  ElMessage.success('已保存')
  creating.value = false
  load()
}

async function del() {
  if (!await confirmBox(`删除位置「${form.name}」？（需先移走其中的物品和子位置）`, '确认', { type: 'warning' })) return
  await api.deleteLocation(form.id)
  ElMessage.success('已删除')
  Object.assign(form, { id: null })
  load()
}

onMounted(load)
</script>

<style scoped>
.loc-page { display: flex; gap: 14px; max-width: 1100px; min-height: 100%; }
.loc-page > .m-card { margin-top: 0; } /* 抵消全局相邻卡片边距，左右面板等高 */
.tree-card {
  width: 340px; flex-shrink: 0; padding: 14px;
  display: flex; flex-direction: column;
}
.loc-tree { flex: 1; min-height: 0; overflow: auto; }
.edit-card { flex: 1; min-width: 0; }
</style>

<style scoped>
.loc-upload :deep(.el-upload) { display: block; }
.loc-empty {
  width: 220px; height: 132px;
  border: 1.5px dashed var(--m-border);
  border-radius: 14px;
  background: var(--m-bg);
  display: flex; flex-direction: column;
  align-items: center; justify-content: center;
  gap: 4px; color: var(--m-text2); cursor: pointer;
  transition: border-color 0.15s, color 0.15s;
}
.loc-empty:hover { border-color: var(--el-color-primary); color: var(--el-color-primary); }
.loc-preview {
  position: relative;
  width: 220px; height: 132px;
  border-radius: 14px; overflow: hidden;
  border: 1px solid var(--m-border);
}
.loc-img { width: 100%; height: 100%; display: block; }
.loc-ops {
  position: absolute; top: 8px; right: 8px;
  display: flex; gap: 6px; align-items: center;
  opacity: 0; transition: opacity 0.15s;
}
.loc-preview:hover .loc-ops { opacity: 1; }
.loc-tip {
  position: absolute; left: 0; right: 0; bottom: 0;
  padding: 3px 8px; font-size: 11px; color: #fff;
  background: linear-gradient(transparent, rgba(0, 0, 0, 0.55));
  opacity: 0; transition: opacity 0.15s;
}
.loc-preview:hover .loc-tip { opacity: 1; }
</style>
