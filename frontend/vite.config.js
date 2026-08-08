import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  server: {
    host: true, // 允许 Docker 容器外访问
    port: 5173,
    proxy: {
      // 前端统一请求 /api，由 Vite 代理转发到后端，避免跨域
      '/api': {
        // Docker 中通过环境变量指向 backend 服务，本地默认 localhost
        target: process.env.VITE_API_TARGET || 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
})
