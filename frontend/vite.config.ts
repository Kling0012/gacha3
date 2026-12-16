import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 開発（Dev の入れ物）は /api を backend（:8000）へ。サーバー無しのデモは VITE_API=mock vite build --base ./
// 見せる用の版（pon.klinglab.app）は `npm run build:pon`（--mode pon）: 入口 site.html、出力 dist-pon、ホームとガイドだけ
export default defineConfig(({ mode }) => {
  const site = mode === 'pon'
  return {
    plugins: [vue()],
    define: { 'import.meta.env.VITE_SITE': JSON.stringify(site ? 'pon' : '') },
    build: {
      target: 'es2020',
      cssCodeSplit: true,
      ...(site ? { outDir: 'dist-pon', rollupOptions: { input: 'site.html' } } : {}),
    },
    server: {
      host: '0.0.0.0',
      // Dev を gacha-dev.klinglab.app のホスト名で開けるようにする
      allowedHosts: ['.klinglab.app'],
      port: 5173,
      // 本番（nginx）と同じ頭書きを Dev の HTML にも付ける（#453）
      headers: {
        'X-Frame-Options': 'DENY',
        'Content-Security-Policy': "frame-ancestors 'none'",
        'X-Content-Type-Options': 'nosniff',
        'Referrer-Policy': 'strict-origin-when-cross-origin',
      },
      proxy: {
        '/api': { target: 'http://localhost:8000', changeOrigin: true },
        '/health': { target: 'http://localhost:8000', changeOrigin: true },
        // 共有ページ /c/:id は backend の HTML（2026-11-24）
        '^/c/': { target: 'http://localhost:8000', changeOrigin: true },
      },
    },
  }
})
