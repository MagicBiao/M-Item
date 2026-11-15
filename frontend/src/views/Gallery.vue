<template>
  <div class="m-page">
    <div class="m-toolbar">
      <h3 class="m-title" style="margin:0"><el-icon><Picture /></el-icon> 图库管理</h3>
      <div style="flex:1" />
      <el-radio-group v-model="sort" size="small" @change="search">
        <el-radio-button value="taken">按拍摄日期</el-radio-button>
        <el-radio-button value="added">按添加日期</el-radio-button>
      </el-radio-group>
      <el-radio-group v-model="filter" size="small" @change="search">
        <el-radio-button value="all">全部</el-radio-button>
        <el-radio-button value="orphan">
          未使用{{ stats ? ` (${stats.orphan_count})` : '' }}
        </el-radio-button>
        <el-radio-button value="used">已使用</el-radio-button>
      </el-radio-group>
      <el-button type="danger" plain size="small" :disabled="!stats?.orphan_count"
                 @click="cleanupAll">
        清理未使用图片
      </el-button>
    </div>

    <div class="m-sub" style="margin-bottom:12px">
      共 {{ total }} 张 · 占用 {{ fmtSize(stats?.total_size) }}。
      排序默认按拍摄日期（EXIF），无拍摄日期时按添加日期。
      删除物品/分类后图片不会立即删除，会出现在"未使用"里，确认后一键清理；
      标记为系统图片的除外（不可删除、不参与未使用统计与清理）。
    </div>

    <div class="gal-grid">
      <div v-for="img in images" :key="img.id" class="m-card gal-item">
        <el-image v-if="!img.is_doc" :src="img.thumb_url" :preview-src-list="picUrls"
                  :initial-index="picUrls.indexOf(img.url)" fit="cover"
                  class="gal-pic" preview-teleported hide-on-click-modal>
          <template #placeholder>
            <div class="gal-pic gal-loading"><el-icon><Loading /></el-icon></div>
          </template>
        </el-image>
        <a v-else :href="img.url" target="_blank" class="gal-pic gal-doc">
          <el-icon :size="30"><Document /></el-icon>
          <span>{{ img.ext.toUpperCase() }} 文件</span>
        </a>
        <div class="gal-info">
          <div class="gal-name" :title="img.original_name">{{ img.original_name }}</div>
          <div class="m-sub">{{ img.taken_at ? `拍摄 ${img.taken_at.slice(0, 10)}` : `添加 ${(img.created_at || '').slice(0, 10)}` }} · {{ fmtSize(img.size) }}</div>
          <div class="gal-refs">
            <el-tag v-if="img.is_system" size="small" type="warning" effect="dark">系统图片</el-tag>
            <el-tag v-for="(r, i) in img.refs" :key="i" size="small" effect="plain"
                    :type="r.target_name ? 'success' : 'info'" style="max-width:100%">
              {{ r.label }}{{ r.target_name ? `·${r.target_name}` : '' }}
            </el-tag>
            <el-tag v-if="!img.is_system && !img.refs.length" size="small" type="danger" effect="plain">未使用</el-tag>
          </div>
        </div>
        <div class="gal-ops">
          <el-button link size="small" :type="img.is_system ? 'warning' : 'info'"
                     @click="toggleSystem(img)">
            {{ img.is_system ? '取消系统标记' : '设为系统图片' }}
          </el-button>
          <el-button v-if="!img.is_system && !img.refs.length" link type="danger" size="small"
                     @click="delOne(img)">删除</el-button>
        </div>
      </div>
    </div>
    <el-empty v-if="!images.length" description="没有图片" />

    <div style="display:flex;justify-content:center;margin-top:16px">
      <el-pagination background layout="prev, pager, next" :total="total"
                     :page-size="60" v-model:current-page="page" @current-change="load" />
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'
import { confirmBox, fmtSize } from '../constants'
import { useLoader } from '../composables/useLoader'

const images = ref([])
const total = ref(0)
const stats = ref(null)
const sort = ref('taken')
const filter = ref('all')
const page = ref(1)
// 预览列表与索引都用过滤掉 PDF 后的 URL，避免存在 PDF 时点图跳错
const picUrls = computed(() => images.value.filter((i) => !i.is_doc).map((i) => i.url))

const { run: runLoad } = useLoader({
  fetch: () => api.listImages({ sort: sort.value, filter: filter.value, page: page.value, page_size: 60 }),
  apply: (data) => {
    images.value = data.images
    total.value = data.total
  },
})

async function load() {
  await runLoad()
  stats.value = await api.imageStats()
}

function search() {
  page.value = 1  // 排序/筛选变化回到第一页
  load()
}

async function cleanupAll() {
  const { orphan_count: n, orphan_size: size } = stats.value
  if (!await confirmBox(
    `将永久删除 ${n} 张未使用图片（${fmtSize(size)}），删除后不可恢复。`,
    '清理确认', { type: 'warning', confirmButtonText: '删除' })) return
  const r = await api.cleanupImages(null)
  ElMessage.success(`已清理 ${r.deleted} 张`)
  load()
}

async function delOne(img) {
  if (!await confirmBox(`删除「${img.original_name}」？文件将一并删除。`, '确认', { type: 'warning' })) return
  await api.deleteImage(img.id)
  load()
}

async function toggleSystem(img) {
  await api.setSystemImage(img.id, !img.is_system)
  ElMessage.success(img.is_system ? '已取消系统标记' : '已标记为系统图片（不可删除、不参与清理）')
  load()
}

onMounted(load)
</script>

<style scoped>
.gal-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 12px; }
.gal-item { overflow: hidden; display: flex; flex-direction: column; }
.gal-pic { width: 100%; aspect-ratio: 1; object-fit: cover; display: block; background: var(--m-bg); }
.gal-loading { display: flex; align-items: center; justify-content: center; color: var(--m-text2); }
.gal-doc {
  display: flex; flex-direction: column; gap: 6px; align-items: center; justify-content: center;
  color: var(--m-text2); text-decoration: none;
}
.gal-info { padding: 8px 10px 4px; }
.gal-name { font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gal-refs { display: flex; gap: 4px; flex-wrap: wrap; margin-top: 5px; }
.gal-refs .el-tag { overflow: hidden; text-overflow: ellipsis; }
.gal-ops { text-align: right; padding: 0 6px 6px; }
</style>
