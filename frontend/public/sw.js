// Service Worker 缓存策略：
// - /assets/（带 hash 的构建产物）：缓存优先 —— 文件名变化即 URL 变化，不会拿到旧资源
// - 页面导航：网络优先，失败回退缓存的 index.html（离线壳，PWA 离线可打开）
// - 图标/manifest 等非 hash 资源：网络优先，失败回退缓存（发版后能拿到新图标）
const CACHE = 'mitem-v3'
const HASHED_PREFIX = '/assets/'

self.addEventListener('install', (e) => self.skipWaiting())

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  )
})

function putInCache(request, resp) {
  // 只缓存成功响应，避免 404/500 被离线反复回放（v2 审阅 N5）
  if (!resp || !resp.ok) return Promise.resolve()
  const copy = resp.clone()
  return caches.open(CACHE).then((c) => c.put(request, copy))
}

self.addEventListener('fetch', (e) => {
  const req = e.request
  if (req.method !== 'GET') return
  const url = new URL(req.url)
  if (url.origin !== location.origin) return

  // 带 hash 的静态资源：缓存优先
  if (url.pathname.startsWith(HASHED_PREFIX)) {
    e.respondWith(
      caches.match(req).then(
        (hit) => hit || fetch(req).then((resp) => {
          putInCache(req, resp)
          return resp.clone()
        })
      )
    )
    return
  }

  // 页面导航：网络优先，离线回退 index.html
  if (req.mode === 'navigate') {
    e.respondWith(
      fetch(req).then((resp) => {
        putInCache('/index.html', resp)
        return resp.clone()
      }).catch(() => caches.match('/index.html'))
    )
    return
  }

  // 图标、manifest 等非 hash 静态资源：网络优先，失败回退缓存
  if (url.pathname === '/favicon.png' || url.pathname === '/manifest.webmanifest' ||
      /\.(png|ico|svg|js|css|woff2?|webmanifest)$/.test(url.pathname)) {
    e.respondWith(
      fetch(req).then((resp) => {
        putInCache(req, resp)
        return resp.clone()
      }).catch(() => caches.match(req))
    )
  }
})
