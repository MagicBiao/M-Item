import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    component: () => import('../layout/AppLayout.vue'),
    children: [
      { path: '', name: 'dashboard', component: () => import('../views/Dashboard.vue'), meta: { title: '总览' } },
      { path: 'items', name: 'items', component: () => import('../views/Items.vue'), props: { itemType: 'physical' }, meta: { title: '物品' } },
      { path: 'items/new', name: 'item-new', component: () => import('../views/ItemEdit.vue'), props: { itemType: 'physical' }, meta: { title: '新增实物' } },
      { path: 'virtual', name: 'virtual-items', component: () => import('../views/Items.vue'), props: { itemType: 'virtual' }, meta: { title: '虚拟物品' } },
      { path: 'virtual/new', name: 'virtual-new', component: () => import('../views/ItemEdit.vue'), props: { itemType: 'virtual' }, meta: { title: '新增虚拟物品' } },
      { path: 'items/:id', name: 'item-detail', component: () => import('../views/ItemDetail.vue'), meta: { title: '物品详情' } },
      { path: 'items/:id/edit', name: 'item-edit', component: () => import('../views/ItemEdit.vue'), meta: { title: '编辑物品' } },
      { path: 'categories', name: 'categories', component: () => import('../views/Categories.vue'), meta: { title: '分类管理' } },
      { path: 'tags', name: 'tags', component: () => import('../views/Tags.vue'), meta: { title: '标签管理' } },
      { path: 'locations', name: 'locations', component: () => import('../views/Locations.vue'), meta: { title: '位置管理' } },
      { path: 'todos', name: 'todos', component: () => import('../views/Todos.vue'), meta: { title: '待办' } },
      { path: 'plans', name: 'plans', component: () => import('../views/Plans.vue'), meta: { title: '计划' } },
      { path: 'plans/:id', name: 'plan-detail', component: () => import('../views/PlanDetail.vue'), meta: { title: '计划详情' } },
      { path: 'gallery', name: 'gallery', component: () => import('../views/Gallery.vue'), meta: { title: '图库' } },
      { path: 'settings', name: 'settings', component: () => import('../views/Settings.vue'), meta: { title: '设置' } },
    ],
  },
  { path: '/login', name: 'login', component: () => import('../views/Login.vue'), meta: { title: '登录' } },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({ history: createWebHistory(), routes })

export default router
