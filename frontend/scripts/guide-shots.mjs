// ホームとガイドの画面の見本を撮り直す。本物のサーバーは使わず、mock（ブラウザの中の偽データ）で撮る。
// 使い方: cd frontend && NODE_PATH="$(npm root -g)" node scripts/guide-shots.mjs
//   Playwright（chromium）が要る。出力は public/img/guide/<key>-<light|dark>.png。
import { spawn, execFileSync } from 'node:child_process'
import { createRequire } from 'node:module'
import { mkdtempSync, rmSync, mkdirSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const out = join(root, 'public/img/guide')
const dist = mkdtempSync(join(process.env.TMPDIR || tmpdir(), 'guide-shots-'))
const port = 4000 + Math.floor(Math.random() * 900)
const vite = join(root, 'node_modules/.bin/vite')

execFileSync(vite, ['build', '--base', './', '--outDir', dist, '--emptyOutDir'], { cwd: root, env: { ...process.env, VITE_API: 'mock' }, stdio: 'inherit' })
const srv = spawn(vite, ['preview', '--outDir', dist, '--port', String(port), '--strictPort', '--host', '127.0.0.1'], { cwd: root, stdio: 'ignore' })
const base = `http://127.0.0.1:${port}/`
mkdirSync(out, { recursive: true })

try {
  for (let i = 0; i < 50; i++) { try { if ((await fetch(base)).ok) break } catch { /* まだ */ } await new Promise((r) => setTimeout(r, 200)) }
  const browser = await chromium.launch()
  for (const theme of ['light', 'dark']) {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, colorScheme: theme, reducedMotion: 'reduce', locale: 'ja-JP' })
    const page = await ctx.newPage()
    await page.goto(`${base}#/login`)
    await page.fill('input[name=email]', 'demo@example.com')
    await page.fill('input[name=password]', 'password1234')
    await page.click('button[type=submit]')
    await page.waitForURL(/#\/p/)

    // ガチャの中身
    await page.goto(`${base}#/p/10/g/50`)
    await page.waitForSelector('table')
    await page.waitForTimeout(400)
    await page.screenshot({ path: join(out, `set-${theme}.png`) })

    // 回す: 偽データに新しいメンバーを作って 11 連
    await page.goto(`${base}#/p/10/g/50/run`)
    await page.fill('input[name=listener]', 'メンバーD')
    await page.fill('input[aria-label="連数"]', '11')
    await page.click('button[type=submit][form=draw-form]')
    await page.waitForSelector('text=受け取りリンクをコピー')
    await page.addStyleTag({ content: '.toaster { display: none !important }' })
    // 撮影用のサーバーの URL は見本に写さない
    await page.evaluate(() => { for (const a of document.querySelectorAll('main a[href*="127.0.0.1"]')) a.style.visibility = 'hidden' })
    await page.evaluate(() => { const h = [...document.querySelectorAll('main *')].find((e) => e.children.length < 3 && /^メンバーD · 11連/.test(e.textContent ?? '')); if (h) window.scrollBy(0, h.getBoundingClientRect().top - 72) })
    await page.waitForTimeout(800)
    await page.screenshot({ path: join(out, `run-${theme}.png`) })
    await ctx.close()

    // 受け取りページ: スマホの幅、ログインなし
    const phone = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, colorScheme: theme, reducedMotion: 'reduce', locale: 'ja-JP', isMobile: true, hasTouch: true })
    const p2 = await phone.newPage()
    await p2.goto(`${base}#/dl/demo`)
    await p2.waitForSelector('.list .item')
    await p2.waitForTimeout(400)
    await p2.screenshot({ path: join(out, `receive-${theme}.png`) })
    await phone.close()
  }
  await browser.close()
  console.log(`撮影: ${out}`)
} finally {
  srv.kill()
  rmSync(dist, { recursive: true, force: true })
}
