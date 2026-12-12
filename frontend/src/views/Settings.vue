<template>
  <div class="m-page" style="max-width:760px">
    <!-- 外观 -->
    <div class="m-card m-card-pad">
      <div class="m-title"><el-icon><Brush /></el-icon> 外观</div>
      <el-form label-width="100px">
        <el-form-item label="主题色">
          <div class="m-flex">
            <div v-for="c in THEME_COLORS" :key="c.value"
                 class="color-dot" :class="{ active: settings.themeColor === c.value }"
                 :style="{ background: c.value }" :title="c.name"
                 @click="setColor(c.value)" />
            <el-color-picker :model-value="settings.themeColor" size="small" @change="setColor" />
          </div>
        </el-form-item>
        <el-form-item label="深色模式">
          <el-switch v-model="dark" @change="toggleDark" />
          <span class="m-sub" style="margin-left:10px">夜间使用不刺眼</span>
        </el-form-item>
      </el-form>
    </div>

    <!-- 图像处理 -->
    <div class="m-card m-card-pad" style="margin-top:14px">
      <div class="m-title"><el-icon><Picture /></el-icon> 图片处理参数</div>
      <el-form label-width="140px" style="max-width:520px">
        <el-form-item label="最长边（px）">
          <el-input-number v-model="img.max_edge" :min="480" :max="4096" :step="160" />
        </el-form-item>
        <el-form-item label="压缩质量">
          <el-slider v-model="img.quality" :min="40" :max="95" style="width:200px" />
        </el-form-item>
        <el-form-item label="缩略图边长（px）">
          <el-input-number v-model="img.thumb_edge" :min="160" :max="960" :step="80" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="saveImage">保存参数</el-button>
          <span class="m-sub" style="margin-left:10px">对之后上传的图片生效，统一全站清晰度和大小</span>
        </el-form-item>
      </el-form>
    </div>

    <!-- 密码保护 -->
    <div class="m-card m-card-pad" style="margin-top:14px">
      <div class="m-title"><el-icon><Lock /></el-icon> 密码保护</div>
      <el-form label-width="140px" style="max-width:520px">
        <el-form-item label="启用密码保护">
          <el-switch :model-value="authEnabled" :disabled="!hasPassword" @change="toggleAuth" />
          <span v-if="!hasPassword" class="m-sub" style="margin-left:10px">请先设置密码</span>
        </el-form-item>
        <el-form-item label="设置密码">
          <el-button size="small" @click="pwdVisible = true">{{ hasPassword ? '修改密码' : '设置密码' }}</el-button>
        </el-form-item>
      </el-form>
      <div class="m-sub">家庭局域网自用可以不开；开放公网访问时建议开启。</div>
    </div>

    <!-- AI 接入（MCP） -->
    <div class="m-card m-card-pad" style="margin-top:14px">
      <div class="m-title"><el-icon><Connection /></el-icon> AI 接入（MCP）</div>
      <el-form label-width="140px" style="max-width:640px">
        <el-form-item label="启用 MCP 服务">
          <el-switch :model-value="mcp.enabled" @change="toggleMcp" />
          <span class="m-sub" style="margin-left:10px">开启后 AI 客户端可读写物品数据</span>
        </el-form-item>
        <el-form-item label="接入地址（URL）">
          <el-input :model-value="mcpUrl" readonly>
            <template #append>
              <el-button @click="copyText(mcpUrl)">复制</el-button>
            </template>
          </el-input>
        </el-form-item>
        <el-form-item label="访问令牌">
          <el-input :model-value="mcp.token" readonly type="password" show-password>
            <template #append>
              <el-button @click="copyText(mcp.token, '令牌已复制')">复制</el-button>
            </template>
          </el-input>
          <div class="m-sub" style="width:100%">
            请求头 <code>Authorization: Bearer &lt;令牌&gt;</code>；令牌长期有效，重置后旧令牌立即失效
          </div>
        </el-form-item>
        <el-form-item label="客户端配置示例">
          <div style="width:100%">
            <pre class="mcp-snippet">{{ mcpSnippet }}</pre>
            <el-button size="small" :icon="CopyDocument" @click="copyText(mcpSnippet, '配置示例已复制')">
              复制配置
            </el-button>
          </div>
        </el-form-item>
        <el-form-item>
          <el-button type="danger" plain @click="rotateMcp">重置令牌</el-button>
          <span class="m-sub" style="margin-left:10px">令牌泄露时使用；重置后需同步更新所有 AI 客户端</span>
        </el-form-item>
      </el-form>
      <div class="m-sub">
        支持 Streamable HTTP 的 MCP 客户端（Claude Desktop、DSH、Cursor 等）可直接接入；
        可用的工具：查询/新增/修改/删除物品、状态与挂靠、购买/售出/使用/价值记录、分类/位置/标签、待办与总览。
      </div>
    </div>

    <!-- 图库管理 -->
    <div class="m-card m-card-pad" style="margin-top:14px">
      <div class="m-title"><el-icon><Picture /></el-icon> 图库管理</div>
      <el-descriptions :column="3" border size="small" style="max-width:560px">
        <el-descriptions-item label="图片数量">{{ gallery.count }}</el-descriptions-item>
        <el-descriptions-item label="占用空间">{{ fmtSize(gallery.total_size) }}</el-descriptions-item>
        <el-descriptions-item label="未使用图片">{{ gallery.orphan_count }} 张</el-descriptions-item>
      </el-descriptions>
      <div class="m-toolbar" style="margin-top:14px">
        <el-button type="primary" plain @click="router.push('/gallery')">进入图库</el-button>
        <el-button type="danger" plain :disabled="!gallery.orphan_count" @click="cleanupOrphans">
          清理未使用图片
        </el-button>
      </div>
      <div class="m-sub">删除物品/分类后图片会留在图库"未使用"区，在这里或图库页确认清理。</div>
    </div>

    <!-- 数据 -->
    <div class="m-card m-card-pad" style="margin-top:14px">
      <div class="m-title"><el-icon><Coin /></el-icon> 数据</div>
      <el-descriptions :column="3" border size="small" style="max-width:560px">
        <el-descriptions-item label="数据库大小">{{ fmtSize(store.db_size) }}</el-descriptions-item>
        <el-descriptions-item label="图片数量">{{ store.image_count }}</el-descriptions-item>
        <el-descriptions-item label="图片占用">{{ fmtSize(store.image_size) }}</el-descriptions-item>
      </el-descriptions>
      <div class="m-toolbar" style="margin-top:14px">
        <el-button :icon="Download" @click="backup">下载数据库备份</el-button>
        <span class="m-sub">SQLite 单文件备份，也可直接拷贝 data/ 目录</span>
      </div>
      <el-divider style="margin:14px 0" />
      <div class="m-toolbar" style="margin-bottom:0">
        <el-upload :show-file-list="false" :http-request="doRestore" accept=".db">
          <el-button type="danger" plain>恢复数据库备份</el-button>
        </el-upload>
        <span class="m-sub">选择之前下载的 .db 备份文件，将覆盖当前全部数据（图片文件不在数据库内，不会被改动）</span>
      </div>
    </div>

    <div class="m-sub" style="text-align:center;margin-top:20px">
      M-Item · M物品管理系统 v{{ settingsVersion }}
    </div>

    <el-dialog v-model="pwdVisible" title="设置密码" width="380px">
      <el-form label-width="80px">
        <el-form-item v-if="hasPassword" label="旧密码">
          <el-input v-model="pwd.old" type="password" show-password />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input v-model="pwd.new1" type="password" show-password placeholder="至少 6 位" />
        </el-form-item>
        <el-form-item label="确认密码">
          <el-input v-model="pwd.new2" type="password" show-password />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="pwdVisible = false">取消</el-button>
        <el-button type="primary" @click="savePwd">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { CopyDocument, Download } from '@element-plus/icons-vue'
import { api } from '../api'
import { confirmBox, fmtSize, THEME_COLORS, todayLocal } from '../constants'
import { useSettingsStore } from '../stores/settings'

const settings = useSettingsStore()
const router = useRouter()
const img = reactive({ max_edge: 1920, quality: 82, thumb_edge: 480 })
const authEnabled = ref(false)
const hasPassword = ref(false)
const settingsVersion = ref('')
const store = reactive({ db_size: 0, image_count: 0, image_size: 0 })
const gallery = reactive({ count: 0, total_size: 0, orphan_count: 0 })
const pwdVisible = ref(false)
const pwd = reactive({ old: '', new1: '', new2: '' })
const dark = ref(settings.dark)

// ---- AI 接入（MCP）----
const mcp = reactive({ enabled: true, token: '' })
const mcpUrl = computed(() => `${location.origin}/mcp`)
const mcpSnippet = computed(() => JSON.stringify({
  mcpServers: {
    'm-item': {
      type: 'streamableHttp',
      url: mcpUrl.value,
      headers: { Authorization: `Bearer ${mcp.token}` },
    },
  },
}, null, 2))

onMounted(async () => {
  const s = await api.getSettings()
  Object.assign(img, s.image)
  authEnabled.value = s.auth.enabled
  hasPassword.value = !!s.auth.has_password
  settingsVersion.value = s.version
  dark.value = settings.dark
  Object.assign(store, await api.storageStats())
  Object.assign(gallery, await api.imageStats())
  Object.assign(mcp, await api.getMcp())
})

async function toggleMcp(v) {
  const r = await api.setMcp(v)
  mcp.enabled = r.enabled
  ElMessage.success(v ? 'MCP 服务已开启' : 'MCP 服务已关闭')
}

async function rotateMcp() {
  if (!await confirmBox('重置后旧令牌立即失效，所有 AI 客户端需更新配置。确定重置？',
                       '重置 MCP 令牌', { type: 'warning' })) return
  const r = await api.rotateMcpToken()
  mcp.token = r.token
  ElMessage.success('令牌已重置，请更新 AI 客户端配置')
}

async function copyText(text, tip = '已复制') {
  if (!text) return
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text)
    } else {
      // 局域网 HTTP 部署（非安全上下文）下回退到 execCommand
      const ta = document.createElement('textarea')
      ta.value = text
      ta.style.position = 'fixed'
      ta.style.opacity = '0'
      document.body.appendChild(ta)
      ta.select()
      document.execCommand('copy')
      ta.remove()
    }
    ElMessage.success(tip)
  } catch {
    ElMessage.warning('复制失败，请手动选择复制')
  }
}

async function cleanupOrphans() {
  if (!await confirmBox(
    `将永久删除 ${gallery.orphan_count} 张未使用图片，删除后不可恢复。`,
    '清理确认', { type: 'warning', confirmButtonText: '删除' })) return
  const r = await api.cleanupImages(null)
  ElMessage.success(`已清理 ${r.deleted} 张`)
  Object.assign(gallery, await api.imageStats())
}

async function setColor(hex) {
  if (!hex) return
  settings.setColor(hex)
  await settings.saveAppearance()
}

async function toggleDark(v) {
  settings.setDark(v)
  await settings.saveAppearance()
}

async function saveImage() {
  await api.putSettings({ image: { ...img } })
  ElMessage.success('参数已保存')
}

async function toggleAuth(v) {
  if (v) {
    await api.toggleAuth(true)
    ElMessage.success('已开启，下次访问需要登录')
  } else {
    await api.toggleAuth(false)
    ElMessage.success('已关闭')
  }
  authEnabled.value = v
}

async function savePwd() {
  if (pwd.new1.length < 6) return ElMessage.warning('密码至少 6 位')
  if (pwd.new1 !== pwd.new2) return ElMessage.warning('两次输入不一致')
  await api.setPassword({ old_password: pwd.old || undefined, new_password: pwd.new1 })
  // 改密后旧 token 全部失效（后端轮换 secret），需用新密码重新登录
  localStorage.removeItem('mitem_token')
  ElMessage.success('密码已保存，请用新密码重新登录')
  setTimeout(() => { location.href = '/login' }, 1200)
  pwdVisible.value = false
  pwd.old = pwd.new1 = pwd.new2 = ''
}

async function backup() {
  const token = localStorage.getItem('mitem_token')
  const resp = await fetch('/api/settings/backup', {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  })
  if (!resp.ok) {
    ElMessage.error('备份下载失败，请重新登录后再试')
    return
  }
  const blob = await resp.blob()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `mitem-backup-${todayLocal()}.db`
  a.click()
  URL.revokeObjectURL(a.href)
}

async function doRestore({ file }) {
  if (!await confirmBox(
    '将用备份文件覆盖当前全部数据（物品、记录、设置等），不可撤销。确定继续？',
    '恢复数据库', { type: 'warning', confirmButtonText: '覆盖恢复' })) return
  const fd = new FormData()
  fd.append('file', file)
  const token = localStorage.getItem('mitem_token')
  const resp = await fetch('/api/settings/restore', {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: fd,
  })
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}))
    ElMessage.error(typeof err.detail === 'string' ? err.detail : '恢复失败')
    return
  }
  await ElMessage.success('恢复成功，页面即将刷新')
  setTimeout(() => location.reload(), 1200)
}
</script>

<style scoped>
.color-dot {
  width: 26px; height: 26px; border-radius: 50%; cursor: pointer;
  border: 2px solid transparent;
}
.color-dot.active { border-color: var(--m-text); box-shadow: 0 0 0 2px var(--m-card) inset; }
.mcp-snippet {
  margin: 0 0 8px;
  padding: 10px 12px;
  background: var(--m-bg);
  border: 1px solid var(--m-border);
  border-radius: 8px;
  font-size: 12px;
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-all;
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
}
</style>
