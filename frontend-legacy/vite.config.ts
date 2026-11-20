import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url))
    }
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      // メインAPI (FastAPI :8000)
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/health': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/docs': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/openapi.json': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/redoc': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      // 管理者API (FastAPI :8001)
      '/admin': {
        target: 'http://localhost:8001',
        changeOrigin: true,
      },
      // Mailpit Web UI (コンテナ内からアクセス)
      '/mailpit': {
        target: 'http://mailpit:8025',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/mailpit/, '')
      }
    }
  }
})
