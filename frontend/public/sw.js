// 极简 Service Worker：静态资源缓存优先，其余直接走网络。
const CACHE = 'mitem-static-v1'
const STATIC_PREFIXES = ['/assets/', '/icons/', '/favicon.png', '/manifest.webmanifest']

self.addEventListener('install', (e) => self.skipWaiting())

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  )
})

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url)
  if (e.request.method !== 'GET' || !STATIC_PREFIXES.some((p) => url.pathname.startsWith(p))) return
  e.respondWith(
    caches.match(e.request).then(
      (hit) =>
        hit ||
        fetch(e.request).then((resp) => {
          const copy = resp.clone()
          caches.open(CACHE).then((c) => c.put(e.request, copy))
          return resp
        })
    )
  )
})
