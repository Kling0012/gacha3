// ホームの画面の見本を撮る。本物のサーバーは使わず、mock（ブラウザの中の偽データ）で本物の画面を撮り、要る部分だけ切り出す。
// 使い方: cd frontend && NODE_PATH="$(npm root -g)" node scripts/home-shots.mjs
//   Playwright（chromium）と ffmpeg（libaom・libwebp）が要る。
//   出力: public/img/home/<名前>-<light|dark>-<幅>.avif と <名前>-<light|dark>.webp、大きさは src/components/home/shots.ts
//   回す画面は「入力」（名前・連数）と「結果」（景品ごとの個数・受け取りリンク）を別々に切り出す。ホームではこれを横に並べる
import { spawn, execFileSync } from 'node:child_process'
import { createRequire } from 'node:module'
import { mkdtempSync, rmSync, mkdirSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const out = join(root, 'public/img/home')
const work = mkdtempSync(join(process.env.TMPDIR || tmpdir(), 'home-shots-'))
const dist = join(work, 'dist')
const port = 4000 + Math.floor(Math.random() * 900)
const vite = join(root, 'node_modules/.bin/vite')

execFileSync(vite, ['build', '--base', './', '--outDir', dist, '--emptyOutDir'], { cwd: root, env: { ...process.env, VITE_API: 'mock' }, stdio: 'ignore' })
const srv = spawn(vite, ['preview', '--outDir', dist, '--port', String(port), '--strictPort', '--host', '127.0.0.1'], { cwd: root, stdio: 'ignore' })
const base = `http://127.0.0.1:${port}/`
mkdirSync(out, { recursive: true })

const DESK = { width: 1280, height: 800 }
const PHONE = { width: 390, height: 844 }
const SHORT = 'pon.klinglab.app/s/7Kq2xm'
async function tidy(page) {
  await page.addStyleTag({ content: '.toaster { display: none !important } *, *::before, *::after { caret-color: transparent !important }' })
  await page.evaluate((s) => {
    // 撮影用のサーバーの URL は写さず、短い受け取りリンクの形にする
    for (const e of document.querySelectorAll('main a, main p, main span')) if (e.children.length === 0 && /127\.0\.0\.1/.test(e.textContent ?? '')) e.textContent = s
    for (const e of document.body.querySelectorAll('*')) {
      const p = getComputedStyle(e).position
      // 本文の外の固定の帯（スマホの下のタブなど）は写さない。本文の中の固定の帯は元の流れの位置に戻す
      if (!e.closest('main') && p === 'fixed') e.style.display = 'none'
      else if (e.closest('main') && (p === 'fixed' || p === 'sticky')) { e.style.position = 'static'; e.style.transform = 'none' }
    }
  }, SHORT)
  await page.evaluate(() => scrollTo(0, 0))
  await page.waitForTimeout(300)
}
async function login(page) {
  await page.goto(`${base}#/login`)
  await page.fill('input[name=email]', 'demo@example.com')
  await page.fill('input[name=password]', 'password1234')
  await page.click('button[type=submit]')
  await page.waitForURL(/#\/p/)
}
// 偽データを本物らしく: 名前を付け、別のプロジェクトのメンバーと Discord の送り先を用意する（mock の保存を書き換える）
async function seed(page) {
  await page.evaluate(() => {
    const K = 'gachabox-demo:server:v2'
    const d = JSON.parse(localStorage.getItem(K))
    const nm = { 70: 'みるく姫', 71: 'あおい', 72: 'ひなた' }
    for (const t of d.targets) if (nm[t.id]) t.name = nm[t.id]
    if (!d.projects.some((p) => p.id === 11)) {
      d.projects.push({ ...d.projects[0], id: 11, name: '誕生日配信' })
      for (const [id, n] of [[74, 'こはる'], [75, 'ゆず'], [76, 'りん']]) d.targets.push({ ...d.targets[0], id, project_id: 11, name: n, dl_token: `tok${id}`, receive_last_opened_at: null })
    }
    d.discord = { guild: { id: '9001', name: 'みおの特典サーバー' }, category_ids: ['50'], ch: { 70: '51', 71: '52', 74: '54' }, chans: [
      { id: '51', name: 'みるく姫', parent_id: '50', category: '個人' }, { id: '52', name: 'あおい', parent_id: '50', category: '個人' },
      { id: '54', name: 'こはる', parent_id: '50', category: '個人' }, { id: '53', name: '雑談', parent_id: null, category: null }] }
    localStorage.setItem(K, JSON.stringify(d))
  })
  await page.goto('about:blank') // 次の画面は新しく読み込む（読み直しの途中の自動の移動に横取りされない）
}
// 要素の範囲（ページ座標）。maxH を超える分は切る
const rectOf = (page, fn, maxH = Infinity) => page.evaluate(([src, m]) => {
  const r = new Function(`return (${src})()`)().getBoundingClientRect()
  return { x: Math.max(0, Math.round(r.x)), y: Math.round(r.y + scrollY), width: Math.round(r.width), height: Math.round(Math.min(r.height, m)) }
}, [fn.toString(), maxH])

const plans = {
  async run(page) { // 回す: 名前を打って 1 万連。入力と結果を別々に切り出す
    await page.goto(`${base}#/p/10/g/50/run`)
    await page.fill('input[name=listener]', 'みるく姫')
    await page.fill('input[aria-label="連数"]', '10000')
    await page.click('button[type=submit][form=draw-form]')
    await page.waitForSelector('text=受け取りリンクをコピー', { timeout: 60000 })
    await page.waitForTimeout(1500) // 引いた直後の一時的な表示が消えてから測る
    await tidy(page)
    return page.evaluate(() => {
      const pad = innerWidth < 600 ? 16 : 28
      const col = document.querySelector('main li.res').parentElement.getBoundingClientRect()
      const x = Math.max(0, Math.round(col.x - pad)), width = Math.min(innerWidth, Math.round(col.width + pad * 2))
      const at = (y) => Math.round(y + scrollY)
      const h1 = document.querySelector('main h1').getBoundingClientRect()
      // 入力: 題名から、連数の欄と 1連・10連・11連 の段まで
      const quick = [...document.querySelectorAll('main button')].find((b) => b.textContent?.trim() === '11連').getBoundingClientRect()
      const inTop = at(h1.top) - 20, inBottom = at(quick.bottom) + 8
      // 結果: 「みるく姫 · 10000連」の見出しから、受け取りリンクまで
      const head = [...document.querySelectorAll('main *')].filter((e) => e.children.length < 3 && /^みるく姫 · 10,?000連/.test(e.textContent?.trim() ?? '')).at(-1).getBoundingClientRect()
      const link = [...document.querySelectorAll('main p, main a, main span')].find((e) => e.children.length === 0 && /pon\.klinglab\.app/.test(e.textContent ?? '')).getBoundingClientRect()
      const outTop = at(head.top) - 16, outBottom = at(link.bottom) + 20
      return { clips: { in: { x, y: inTop, width, height: inBottom - inTop }, out: { x, y: outTop, width, height: outBottom - outTop } } }
    })
  },
  async pity(page) { // 天井: ガチャの中身の天井の欄を開く
    await page.goto(`${base}#/p/10/g/50`)
    await page.waitForFunction(() => [...document.querySelectorAll('summary')].some((e) => e.textContent?.startsWith('天井')))
    await page.evaluate(() => { const s = [...document.querySelectorAll('summary')].find((e) => e.textContent?.startsWith('天井')); s.parentElement.setAttribute('open', '') })
    await tidy(page)
    return { clip: await rectOf(page, () => [...document.querySelectorAll('summary')].find((e) => e.textContent?.startsWith('天井')).parentElement) }
  },
  async people(page) { // 名簿: 全部のプロジェクトのメンバー
    await page.goto(`${base}#/listeners`)
    await page.waitForSelector('main ul.list:not([aria-busy])')
    await tidy(page)
    return { clip: await rectOf(page, () => document.querySelector('main ul.list:not([aria-busy])')) }
  },
  async discord(page) { // Discord の送り先
    await page.goto(`${base}#/discord`)
    await page.waitForSelector('#to-h')
    await page.waitForFunction(() => /みるく姫/.test(document.querySelector('#to-h').closest('section').textContent ?? ''), null, { timeout: 15000 })
    await page.waitForTimeout(400)
    await tidy(page)
    return { clip: await rectOf(page, () => document.querySelector('#to-h').closest('section')) }
  },
  async local(page) { // 登録なしで試す: ガチャの見本の一覧（端末の保存は空のまま）
    await page.goto(`${base}#/local`)
    await page.waitForSelector('main .templates .tpl')
    await tidy(page)
    const c = await rectOf(page, () => document.querySelector('main .templates').closest('section'))
    const pad = 16 // 枠の線が切れないよう周りに余白
    return { clip: { x: Math.max(0, c.x - pad), y: c.y - pad, width: c.width + pad * 2, height: c.height + pad * 2 } }
  },
  async receive(page) { // 受け取りページ: ログインなしで開いた形。上から 1 画面ぶん
    await page.goto(`${base}#/dl/demo`)
    await page.waitForSelector('main ul.list li.item') // 読み込み中の骨組み（.list .item）ではなく、本物の一覧を待つ
    await page.waitForFunction(() => !document.querySelector('main div.list[aria-hidden]'))
    await tidy(page)
    return { clip: await rectOf(page, () => document.querySelector('main'), page.viewportSize().width < 600 ? 760 : 560) }
  },
}
// 撮る組: 名前 → [撮り方, 画面の大きさ]。-sp はスマホの縦の幅で撮った物（スマホの縦の画面だけで使う）
const jobs = [['run', DESK], ['pity', DESK], ['people', DESK], ['discord', DESK], ['receive', DESK], ['local', DESK],
  ['run-sp', PHONE], ['pity-sp', PHONE], ['people-sp', PHONE], ['discord-sp', PHONE], ['receive-sp', PHONE], ['local-sp', PHONE]]
const needLogin = new Set(['run', 'pity', 'people', 'discord', 'receive'])
const camel = (s) => s.replace(/-(\w)/g, (_, c) => c.toUpperCase())

const enc = (src, dst, w, args) => execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-i', src, '-vf', `scale=${w}:-2:flags=lanczos`, ...args, dst])
const avif = ['-c:v', 'libaom-av1', '-still-picture', '1', '-crf', '30', '-cpu-used', '4', '-pix_fmt', 'yuv420p']
const webp = ['-c:v', 'libwebp', '-quality', '80']
const meta = {}

try {
  for (let i = 0; i < 50; i++) { try { if ((await fetch(base)).ok) break } catch { /* まだ */ } await new Promise((r) => setTimeout(r, 200)) }
  const browser = await chromium.launch()
  for (const [key, vp] of jobs.filter(([k]) => !process.env.ONLY || process.env.ONLY.split(',').includes(k))) {
    const plan = key.replace('-sp', '')
    for (const theme of ['light', 'dark']) {
      let ctx, page, r
      for (let tryNo = 1; ; tryNo++) { // 偽データの読み込みがたまに遅れるので 1 回だけやり直す
        ctx = await browser.newContext({ viewport: vp, deviceScaleFactor: 2, colorScheme: theme, reducedMotion: 'reduce', locale: 'ja-JP', ...(vp === PHONE ? { isMobile: true, hasTouch: true } : {}) })
        page = await ctx.newPage()
        try {
          if (needLogin.has(plan)) { await login(page); await seed(page) }
          r = await plans[plan](page)
          break
        } catch (e) { await ctx.close(); if (tryNo >= 2) throw e; console.log(key, theme, 'やり直し', e.message.split('\n')[0]) }
      }
      await page.waitForTimeout(400)
      const clips = r.clips ? Object.fromEntries(Object.entries(r.clips).map(([k, c]) => [`${key}-${k}`.replace('-sp-', '-sp-'), c])) : { [key]: r.clip }
      for (const [name, clip] of Object.entries(clips)) {
        const png = join(work, `${name}-${theme}.png`)
        await page.screenshot({ path: png, clip, fullPage: true })
        meta[camel(name)] = { w: clip.width, h: clip.height }
        for (const x of [clip.width, clip.width * 2]) enc(png, join(out, `${name}-${theme}-${x}.avif`), x, avif)
        enc(png, join(out, `${name}-${theme}.webp`), clip.width, webp)
        console.log(name, theme, clip.width, clip.height)
      }
      await ctx.close()
    }
  }
  await browser.close()
  if (!process.env.ONLY) writeFileSync(join(root, 'src/components/home/shots.ts'), `// scripts/home-shots.mjs が書く。ホームの見本の大きさ（CSS px）\nexport const shots = ${JSON.stringify(meta)} as const\n`)
} finally {
  srv.kill()
  rmSync(work, { recursive: true, force: true })
}
