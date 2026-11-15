<template>
  <div class="login-wrap">
    <div class="m-card login-card">
      <div class="logo-badge">M</div>
      <h2 style="margin:12px 0 2px">M-Item</h2>
      <div class="m-sub" style="margin-bottom:20px">M物品管理系统</div>
      <el-input v-model="password" type="password" show-password size="large"
                placeholder="请输入密码" @keyup.enter="doLogin" />
      <el-button type="primary" size="large" style="width:100%;margin-top:14px" :loading="loading" @click="doLogin">
        进入系统
      </el-button>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const router = useRouter()
const password = ref('')
const loading = ref(false)

onMounted(async () => {
  const s = await api.authStatus()
  if (!s.enabled) { router.replace('/'); return }
  // 已持 token 时静默校验一次，有效则直接进入系统
  const token = localStorage.getItem('mitem_token')
  if (token) {
    try {
      const resp = await fetch('/api/settings', {
        headers: { Authorization: `Bearer ${token}` },
      })
      if (resp.ok) { router.replace('/'); return }
      localStorage.removeItem('mitem_token')  // 失效 token 清掉
    } catch { /* 网络异常留在登录页 */ }
  }
})

async function doLogin() {
  if (!password.value) return
  loading.value = true
  try {
    const r = await api.login(password.value)
    if (r.token) {
      localStorage.setItem('mitem_token', r.token)
      router.replace('/')
    }
  } catch { /* 拦截器已提示 */ }
  finally { loading.value = false }
}
</script>

<style scoped>
.login-wrap {
  height: 100%;
  display: flex; align-items: center; justify-content: center;
  background: var(--m-bg);
}
.login-card {
  width: 320px; padding: 34px 30px;
  display: flex; flex-direction: column; align-items: center;
  text-align: center;
}
.logo-badge {
  width: 54px; height: 54px; border-radius: 15px;
  background: var(--el-color-primary); color: #fff;
  font-size: 28px; font-weight: 700;
  display: flex; align-items: center; justify-content: center;
}
</style>
