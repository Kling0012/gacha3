import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 開発（Dev の入れ物）は /api を backend（:8000）へ。サーバー無しのデモは VITE_API=mock vite build --base ./
export default defineConfig({
  plugins: [vue()],
  build: { target: 'es2020', cssCodeSplit: true },
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
      '/health': { target: 'http://localhost:8000', changeOrigin: true },
    },
  },
})
