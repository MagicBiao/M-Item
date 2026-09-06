<template>
  <el-container class="app-shell">
    <!-- 桌面侧边栏 -->
    <aside class="sidebar m-hide-mobile">
      <div class="logo">
        <div class="logo-badge">M</div>
        <div>
          <div class="logo-name">M-Item</div>
          <div class="logo-sub">M物品管理系统</div>
        </div>
      </div>
      <el-menu :default-active="active" router class="side-menu">
        <el-menu-item v-for="m in menus" :key="m.path" :index="m.path">
          <el-icon><component :is="m.icon" /></el-icon>
          <span>{{ m.label }}</span>
          <span v-if="m.badge" class="menu-badge">{{ m.badge }}</span>
        </el-menu-item>
      </el-menu>
      <div class="side-foot">
        <el-button text size="small" @click="toggleDark">
          <el-icon><Moon v-if="!settings.dark" /><Sunny v-else /></el-icon>
          {{ settings.dark ? '浅色' : '深色' }}
        </el-button>
      </div>
    </aside>

    <el-container class="main-col">
      <!-- 移动端顶栏 -->
      <header class="mobile-top m-hide-desktop">
        <el-button text @click="drawer = true"><el-icon :size="20"><Menu /></el-icon></el-button>
        <div class="m-flex" style="gap:6px">
          <b style="font-size:15px">M-Item</b>
          <span class="m-sub">M物品管理系统</span>
        </div>
        <el-button text @click="toggleDark">
          <el-icon :size="18"><Moon v-if="!settings.dark" /><Sunny v-else /></el-icon>
        </el-button>
      </header>

      <el-main class="main-area">
        <router-view />
      </el-main>
    </el-container>

    <!-- 移动端抽屉菜单 -->
    <el-drawer v-model="drawer" direction="ltr" size="240px" :with-header="false">
      <div class="logo" style="margin-bottom:10px">
        <div class="logo-badge">M</div>
        <div>
          <div class="logo-name">M-Item</div>
          <div class="logo-sub">M物品管理系统</div>
        </div>
      </div>
      <el-menu :default-active="active" router @select="drawer = false">
        <el-menu-item v-for="m in drawerMenus" :key="m.path" :index="m.path">
          <el-icon><component :is="m.icon" /></el-icon>
          <span>{{ m.label }}</span>
        </el-menu-item>
      </el-menu>
    </el-drawer>

    <!-- 移动端底部 Tab -->
    <nav class="m-bottom-bar">
      <router-link v-for="t in tabs" :key="t.path" :to="t.path"
                   class="tab" :class="{ active: active === t.path }">
        <el-icon :size="20"><component :is="t.icon" /></el-icon>
        <span>{{ t.label }}</span>
      </router-link>
    </nav>
  </el-container>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useSettingsStore } from '../stores/settings'

const settings = useSettingsStore()
const drawer = ref(false)
const route = useRoute()
const active = computed(() => '/' + (route.path.split('/')[1] || ''))

const menus = [
  { path: '/', label: '总览', icon: 'Odometer' },
  { path: '/items', label: '物品', icon: 'Box' },
  { path: '/virtual', label: '虚拟物品', icon: 'CreditCard' },
  { path: '/categories', label: '分类', icon: 'FolderOpened' },
  { path: '/tags', label: '标签', icon: 'CollectionTag' },
  { path: '/locations', label: '位置', icon: 'Location' },
  { path: '/todos', label: '待办', icon: 'List' },
  { path: '/plans', label: '计划', icon: 'Memo' },
  { path: '/settings', label: '设置', icon: 'Setting' },
]
const drawerMenus = [...menus]
const tabs = [
  { path: '/', label: '总览', icon: 'Odometer' },
  { path: '/items', label: '物品', icon: 'Box' },
  { path: '/virtual', label: '虚拟', icon: 'CreditCard' },
  { path: '/todos', label: '待办', icon: 'List' },
  { path: '/settings', label: '我的', icon: 'Setting' },
]

function toggleDark() {
  settings.setDark(!settings.dark)
  settings.saveAppearance()
}
</script>

<style scoped>
.app-shell { height: 100%; }
.sidebar {
  width: 216px;
  flex-shrink: 0;
  background: var(--m-card);
  border-right: 1px solid var(--m-border);
  display: flex;
  flex-direction: column;
  padding: 16px 10px;
}
.logo { display: flex; align-items: center; gap: 10px; padding: 4px 8px 14px; }
.logo-badge {
  width: 38px; height: 38px; border-radius: 11px;
  background: var(--el-color-primary);
  color: #fff; font-weight: 700; font-size: 20px;
  display: flex; align-items: center; justify-content: center;
}
.logo-name { font-weight: 700; font-size: 16px; line-height: 1.2; }
.logo-sub { font-size: 11px; color: var(--m-text2); }
.side-menu { border-right: none; flex: 1; }
.side-menu .el-menu-item { border-radius: 9px; margin: 2px 4px; height: 42px; }
.side-menu .el-menu-item.is-active { background: var(--el-color-primary-light-9); }
.menu-badge {
  margin-left: auto; font-size: 11px;
  background: var(--el-color-primary); color: #fff;
  border-radius: 999px; padding: 0 6px;
}
.side-foot { padding: 8px; }
.main-col { min-width: 0; }
.main-area { padding: 0; overflow-y: auto; }
.mobile-top {
  display: flex; align-items: center; justify-content: space-between;
  padding: 8px 12px;
  background: var(--m-card);
  border-bottom: 1px solid var(--m-border);
  position: sticky; top: 0; z-index: 50;
}
@media (max-width: 768px) {
  .m-hide-desktop { display: flex; }
}
@media (min-width: 769px) {
  .m-hide-desktop { display: none !important; }
}
</style>
