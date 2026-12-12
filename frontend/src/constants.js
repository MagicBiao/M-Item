import { ElMessageBox } from 'element-plus'

export const STATUS = {
  in_use: { label: '在用', type: 'success', color: '#67C23A' },
  idle: { label: '闲置', type: 'info', color: '#909399' },
  lent: { label: '借出', type: 'warning', color: '#E6A23C' },
  disabled: { label: '停用', type: 'info', color: '#73767a' },
  fault: { label: '故障', type: 'danger', color: '#F56C6C' },
  scrapped: { label: '报废', type: 'info', color: '#82848a' },
  sold: { label: '售出', type: 'danger', color: '#c45656' },
  // 子物品：挂靠后由系统设置，用户不可修改（解除挂靠后恢复闲置）
  child: { label: '子物品', type: 'primary', color: '#4F6EF2', readonly: true },
}

// 用户可主动设置的状态（不含子物品）
export const STATUS_OPTIONS = Object.entries(STATUS)
  .filter(([, s]) => !s.readonly)
  .map(([value, s]) => ({ value, label: s.label, type: s.type }))

// 筛选/展示用：包含全部状态（含子物品）
export const STATUS_FILTER_OPTIONS = Object.entries(STATUS).map(([value, s]) => ({
  value, label: s.label, type: s.type,
}))

export const PRICING = {
  none: { label: '不计算' },
  daily: { label: '按日均' },
  per_use: { label: '按次' },
}

export const ITEM_TYPE = {
  physical: { label: '实物' },
  virtual: { label: '虚拟物品' },
}

export const VIRTUAL_TYPE = {
  permanent: { label: '永久' },
  onetime: { label: '单次' },
  monthly: { label: '包月' },
  yearly: { label: '包年' },
}

export const RENEW_CYCLE = {
  month: { label: '按月' },
  year: { label: '按年' },
}

export const REF_LABEL = {
  item_photo: '物品图片',
  item_proof: '购买凭证',
  item_invoice: '发票文件',
  category_icon: '分类图标',
  location_image: '位置图片',
}

export const fmtMoney = (v) =>
  v === null || v === undefined ? '—' : `¥${Number(v).toLocaleString('zh-CN', { maximumFractionDigits: 2 })}`

// 价值涨跌：返回 null 表示无变化（不显示括号）；涨=红、跌=绿
export const valueDelta = (current, initial) => {
  const d = Math.round((Number(current || 0) - Number(initial || 0)) * 100) / 100
  if (!d) return null
  return { value: d, text: d > 0 ? `+${d}` : `${d}`, up: d > 0 }
}

export const deltaClass = (d) => (d > 0 ? 'val-up' : d < 0 ? 'val-down' : '')

export const fmtDate = (s) => (s ? String(s).slice(0, 10) : '—')

// 本地时区的"今天"（YYYY-MM-DD）。toISOString() 按 UTC 取值，
// 东八区每天 0-8 点会错成昨天，表单默认日期统一用这里
export const todayLocal = () => {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

// 统一确认框：点取消返回 false 而不是抛 unhandled rejection
export const confirmBox = (msg, title = '确认', opts = {}) =>
  ElMessageBox.confirm(msg, title, opts).then(() => true).catch(() => false)

export const fmtSize = (n) => {
  if (!n) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB']
  let i = 0
  let v = n
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++ }
  return `${v.toFixed(v >= 10 || i === 0 ? 0 : 1)} ${units[i]}`
}

export const THEME_COLORS = [
  { name: '靛蓝', value: '#4F6EF2' },
  { name: '青绿', value: '#10B981' },
  { name: '暖橙', value: '#F97316' },
  { name: '紫罗兰', value: '#8B5CF6' },
  { name: '湖水蓝', value: '#0EA5E9' },
]

// 十六进制颜色混合（用于生成 Element Plus 主色的浅色/深色梯度）
export function mixColor(hex, other, ratio) {
  const parse = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16))
  const [r1, g1, b1] = parse(hex)
  const [r2, g2, b2] = parse(other)
  const m = (a, b) => Math.round(a + (b - a) * ratio)
  return `#${[m(r1, r2), m(g1, g2), m(b1, b2)].map((v) => v.toString(16).padStart(2, '0')).join('')}`
}
