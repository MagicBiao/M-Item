import axios from 'axios'
import { ElMessage } from 'element-plus'

export const http = axios.create({ timeout: 60000 })

http.interceptors.request.use((cfg) => {
  const token = localStorage.getItem('mitem_token')
  if (token) cfg.headers.Authorization = `Bearer ${token}`
  return cfg
})

// 图床文件（/files/...）走 <img>/<a> 标签时无法带请求头，
// 启用密码保护后由这里统一给响应里的文件 URL 追加 ?token=
const withFileToken = (url) => {
  const t = localStorage.getItem('mitem_token')
  if (!t || typeof url !== 'string' || !url.startsWith('/files/')) return url
  return `${url}${url.includes('?') ? '&' : '?'}token=${encodeURIComponent(t)}`
}
const rewriteFilesUrl = (data) => {
  if (typeof data === 'string') return withFileToken(data)
  if (Array.isArray(data)) return data.map(rewriteFilesUrl)
  if (data && typeof data === 'object') {
    for (const k of Object.keys(data)) data[k] = rewriteFilesUrl(data[k])
  }
  return data
}

http.interceptors.response.use(
  (resp) => rewriteFilesUrl(resp.data),
  (err) => {
    const msg = err.response?.data?.detail || err.message || '请求失败'
    if (err.response?.status === 401 && location.pathname !== '/login') {
      localStorage.removeItem('mitem_token')
      location.href = '/login'
    } else {
      ElMessage.error(typeof msg === 'string' ? msg : JSON.stringify(msg))
    }
    return Promise.reject(err)
  }
)

const fmt = (params) => {
  const p = {}
  for (const [k, v] of Object.entries(params || {})) {
    if (v !== undefined && v !== null && v !== '') p[k] = v
  }
  return p
}

// ---- 物品 ----
export const api = {
  listItems: (params) => http.get('/api/items', { params: fmt(params) }),
  itemOptions: (keyword) => http.get('/api/items/options', { params: fmt({ keyword }) }),
  getItem: (id) => http.get(`/api/items/${id}`),
  getItemFull: (id) => http.get(`/api/items/${id}/full`),
  createItem: (data, parentId) => http.post('/api/items', data, { params: { parent_item_id: parentId } }),
  updateItem: (id, data) => http.put(`/api/items/${id}`, data),
  deleteItem: (id) => http.delete(`/api/items/${id}`),
  setStatus: (id, data) => http.post(`/api/items/${id}/status`, data),
  moveItem: (id, parentId) => http.post(`/api/items/${id}/move`, { parent_id: parentId }),
  batch: (data) => http.post('/api/items/batch', data),
  itemValue: (id) => http.get(`/api/items/${id}/value`),

  // ---- 记录 ----
  addPurchase: (itemId, data) => http.post(`/api/items/${itemId}/purchases`, data),
  updatePurchase: (id, data) => http.put(`/api/purchases/${id}`, data),
  deletePurchase: (id) => http.delete(`/api/purchases/${id}`),
  addSale: (itemId, data) => http.post(`/api/items/${itemId}/sales`, data),
  updateSale: (id, data) => http.put(`/api/sales/${id}`, data),
  deleteSale: (id) => http.delete(`/api/sales/${id}`),
  addUsage: (itemId, data) => http.post(`/api/items/${itemId}/usages`, data),
  updateUsage: (id, data) => http.put(`/api/usages/${id}`, data),
  deleteUsage: (id) => http.delete(`/api/usages/${id}`),
  addValuation: (itemId, data) => http.post(`/api/items/${itemId}/valuations`, data),
  updateValuation: (id, data) => http.put(`/api/valuations/${id}`, data),
  deleteValuation: (id) => http.delete(`/api/valuations/${id}`),

  // ---- 分类 / 标签 / 位置 ----
  categoryTree: () => http.get('/api/categories/tree'),
  createCategory: (d) => http.post('/api/categories', d),
  updateCategory: (id, d) => http.put(`/api/categories/${id}`, d),
  deleteCategory: (id) => http.delete(`/api/categories/${id}`),
  listTags: () => http.get('/api/tags'),
  createTag: (d) => http.post('/api/tags', d),
  updateTag: (id, d) => http.put(`/api/tags/${id}`, d),
  deleteTag: (id) => http.delete(`/api/tags/${id}`),
  locationTree: () => http.get('/api/locations/tree'),
  createLocation: (d) => http.post('/api/locations', d),
  updateLocation: (id, d) => http.put(`/api/locations/${id}`, d),
  deleteLocation: (id) => http.delete(`/api/locations/${id}`),

  // ---- 待办 / 计划 ----
  listTodos: (params) => http.get('/api/todos', { params: fmt(params) }),
  createTodo: (d) => http.post('/api/todos', d),
  updateTodo: (id, d) => http.put(`/api/todos/${id}`, d),
  deleteTodo: (id) => http.delete(`/api/todos/${id}`),
  listPlans: (params) => http.get('/api/plans', { params: fmt(params) }),
  createPlan: (d) => http.post('/api/plans', d),
  getPlanFull: (id) => http.get(`/api/plans/${id}/full`),
  updatePlan: (id, d) => http.put(`/api/plans/${id}`, d),
  deletePlan: (id) => http.delete(`/api/plans/${id}`),
  addPlanTask: (id, d) => http.post(`/api/plans/${id}/tasks`, d),
  updatePlanTask: (id, d) => http.put(`/api/plans/tasks/${id}`, d),
  deletePlanTask: (id) => http.delete(`/api/plans/tasks/${id}`),
  reorderPlanTasks: (id, ids) => http.post(`/api/plans/${id}/tasks/reorder`, { task_ids: ids }),
  linkPlanItem: (id, itemId) => http.post(`/api/plans/${id}/items`, { item_id: itemId }),
  unlinkPlanItem: (id, itemId) => http.delete(`/api/plans/${id}/items/${itemId}`),

  // ---- 图床 ----
  uploadImages: (files, mode = 'normal') => {
    const fd = new FormData()
    for (const f of files) fd.append('files', f)
    return http.post('/api/images/upload', fd, { params: { mode } })
  },
  listImages: (params) => http.get('/api/images', { params: fmt(params) }),
  imageStats: () => http.get('/api/images/stats'),
  orphanImages: () => http.get('/api/images/orphans'),
  cleanupImages: (ids) => http.post('/api/images/cleanup', { image_ids: ids ?? null }),
  deleteImage: (id) => http.delete(`/api/images/${id}`),
  setSystemImage: (id, isSystem) => http.post(`/api/images/${id}/system`, { is_system: isSystem }),
  addRef: (d) => http.post('/api/images/refs', d),
  deleteRef: (id) => http.delete(`/api/images/refs/${id}`),

  // ---- 设置 / 统计 / 认证 ----
  getSettings: () => http.get('/api/settings'),
  putSettings: (d) => http.put('/api/settings', d),
  setPassword: (d) => http.post('/api/settings/password', d),
  toggleAuth: (enabled) => http.post('/api/settings/auth', { enabled }),
  storageStats: () => http.get('/api/settings/storage'),
  dashboard: () => http.get('/api/stats/dashboard'),
  authStatus: () => http.get('/api/auth/status'),
  login: (password) => http.post('/api/auth/login', { password }),
}
