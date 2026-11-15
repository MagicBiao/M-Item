<template>
  <div>
    <div class="m-flex" style="flex-wrap:wrap;gap:10px">
      <div v-for="(img, i) in modelValue" :key="img.ref_id ?? img.image_id ?? i" class="up-item">
        <el-image v-if="!img.is_doc" :src="img.thumb_url || img.url"
                  :preview-src-list="[img.url]" fit="cover"
                  class="up-thumb" preview-teleported />
        <a v-else :href="img.url" target="_blank" class="up-thumb up-doc">
          <el-icon :size="26"><Document /></el-icon>
          <span>PDF</span>
        </a>
        <el-button class="up-del" size="small" type="danger" circle
                   @click="remove(i, img)">
          <el-icon><Close /></el-icon>
        </el-button>
        <div class="up-name">{{ img.original_name }}</div>
      </div>

      <el-upload :show-file-list="false" :http-request="doUpload" multiple
                 :accept="accept">
        <div class="up-thumb up-add">
          <el-icon :size="22"><Plus /></el-icon>
          <span style="font-size:12px">{{ uploading ? '上传中…' : hint }}</span>
        </div>
      </el-upload>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const props = defineProps({
  modelValue: { type: Array, default: () => [] },
  // ref: { ref_type, ref_id } 提供则上传后自动建立引用；否则由父层处理
  refType: { type: String, default: '' },
  refId: { type: Number, default: null },
  mode: { type: String, default: 'normal' },  // normal | icon
  accept: { type: String, default: 'image/*,.pdf' },
  hint: { type: String, default: '添加图片' },
})
const emit = defineEmits(['update:modelValue'])
const uploading = ref(false)

// el-upload multiple 会对每个文件并发触发 http-request，
// 各自基于同一份 props.modelValue 追加会互相覆盖丢图，用队列串行执行
let uploadQueue = Promise.resolve()

function doUpload(opt) {
  uploadQueue = uploadQueue.then(() => uploadOne(opt))
}

async function uploadOne({ file }) {
  uploading.value = true
  try {
    // 购买凭证位上传的 PDF 归入发票引用（item_invoice），避免 PDF 进图片桶被当图片渲染
    const rtype = props.refType === 'item_proof' && /\.pdf$/i.test(file.name || '')
      ? 'item_invoice' : props.refType
    const [img] = await api.uploadImages([file], props.mode)
    if (rtype && props.refId) {
      const ref = await api.addRef({ image_id: img.id, ref_type: rtype, ref_id: props.refId })
      emit('update:modelValue', [...props.modelValue, { ...img, ref_id: ref.id }])
    } else {
      emit('update:modelValue', [...props.modelValue, img])
    }
  } catch { /* 拦截器已提示 */ }
  finally { uploading.value = false }
}

async function remove(idx, img) {
  if (img.ref_id) {
    await api.deleteRef(img.ref_id)   // 只移除引用，图片留在图库（可统一清理）
    const list = [...props.modelValue]
    list.splice(idx, 1)
    emit('update:modelValue', list)
  } else {
    ElMessage.info('该图片尚未保存，直接移除')
    const list = [...props.modelValue]
    list.splice(idx, 1)
    emit('update:modelValue', list)
  }
}
</script>

<style scoped>
.up-item { position: relative; text-align: center; }
.up-thumb {
  width: 76px; height: 76px; border-radius: 10px;
  border: 1px solid var(--m-border);
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 2px; color: var(--m-text2); font-size: 12px;
  background: var(--m-bg); text-decoration: none;
}
.up-add { border-style: dashed; cursor: pointer; color: var(--m-text2); }
.up-add:hover { color: var(--el-color-primary); border-color: var(--el-color-primary); }
.up-doc { display: flex; }
.up-del { position: absolute; top: -6px; right: -6px; padding: 4px; }
.up-name {
  width: 76px; margin-top: 3px;
  font-size: 11px; color: var(--m-text2);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
</style>
