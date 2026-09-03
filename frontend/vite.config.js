import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  server: {
    host: true, // 允许 Docker 容器外访问
    port: 5173,
    // Docker Desktop (Windows/macOS) 的 bind mount 不会向容器内传播 inotify 事件，
    // 导致 Vite 检测不到宿主机文件变化、HMR 失效、始终返回旧模块。
    // 开启轮询监听以适配该场景，避免"改了代码前端不更新"。
    watch: {
      usePolling: true,
      interval: 1000,
    },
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
