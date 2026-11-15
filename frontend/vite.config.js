import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'

export default defineConfig({
  plugins: [
    vue(),
    // element-plus 按需引入：模板里的 el-* 组件自动按需注册并注入样式，
    // 主 chunk 不再全量打包整个组件库（v2 审阅 N12 / S6）
    Components({ resolvers: [ElementPlusResolver()] }),
  ],
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      '/files': 'http://127.0.0.1:8000',
    },
  },
  build: { chunkSizeWarningLimit: 2000 },
})
