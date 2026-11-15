import { ref } from 'vue'

/**
 * 统一请求层（S5）：序号守卫 + loading 状态。
 *
 * 快速切换筛选/路由时，旧请求的响应直接丢弃，apply 只在最新一次结果上执行；
 * 替代各视图手写的请求序号守卫。错误处理：传入 onError 则完全接管
 * （如详情页 404 跳回列表），否则交给 axios 拦截器统一提示。
 *
 * 用法：
 *   const { run: load, loading } = useLoader({
 *     fetch: () => api.listItems(filters),
 *     apply: (data) => { rows.value = data.items },
 *   })
 */
export function useLoader({ fetch, apply, onError }) {
  const loading = ref(false)
  let seq = 0

  async function run(...args) {
    const id = ++seq
    loading.value = true
    try {
      const result = await fetch(...args)
      if (id === seq) apply?.(result, ...args)
      return result
    } catch (e) {
      if (id === seq) onError?.(e)
      return undefined
    } finally {
      if (id === seq) loading.value = false
    }
  }

  return { run, loading }
}
