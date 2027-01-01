// 配備の後、開いたままのタブでメニューを押しても何も起きない（利用者 2026-11-27 11:49 JST「User から出るプランなどのメニューを押しても機能しない」）。
// 配備は www を丸ごと入れ替えるので古い版の JS は消え、遅延読み込みのページ（プラン・設定など）が読めずに移動が止まっていた。
import { fileURLToPath } from 'node:url'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { isStaleChunk, reloadOnce } from '../src/domain/staleChunk.ts'

const SRC = fileURLToPath(new URL('../src/', import.meta.url))

test('古い版の JS が読めない失敗を見分ける（Chrome・Firefox・Safari・MIME・CSS）', () => {
  for (const m of [
    'Failed to fetch dynamically imported module: https://gacha-dev.klinglab.app/assets/Plan-Ab12.js',
    'error loading dynamically imported module: https://x/assets/Plan-Ab12.js',
    'Importing a module script failed.',
    "Failed to load module script: Expected a JavaScript-or-Wasm module script but the server responded with a MIME type of \"text/html\".",
    'Unable to preload CSS for /assets/Plan-Ab12.css',
  ]) assert.equal(isStaleChunk(new TypeError(m)), true, m)
})

test('ほかの失敗は見分けない', () => {
  for (const e of [new Error('Network request failed'), new TypeError("Cannot read properties of undefined (reading 'id')"), null, undefined, 'x', { type: 4 }]) {
    assert.equal(isStaleChunk(e), false, String(e))
  }
})

test('再読み込みは同じ移動先で 10 秒に 1 回だけ（無限に読み直さない）', () => {
  const m = new Map<string, string>()
  const s = { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) }
  assert.equal(reloadOnce(s, '/plan', 1000), true)
  assert.equal(reloadOnce(s, '/plan', 5000), false)
  assert.equal(reloadOnce(s, '/settings/account', 6000), true)
  assert.equal(reloadOnce(s, '/settings/account', 17000), true)
  const broken = { getItem: () => { throw new Error('denied') }, setItem: () => { throw new Error('denied') } }
  assert.equal(reloadOnce(broken, '/plan', 1000), true)
})

test('ルーターの移動の失敗で、古い版なら移動先を読み直す', () => {
  const r = readFileSync(SRC + 'router.ts', 'utf8')
  assert.match(r, /router\.onError\(/)
  assert.match(r, /isStaleChunk\(/)
  assert.match(r, /location\.assign\(/)
})

// アカウントのメニューは上のバーの右端（2026-11-28 の枠）。形は style.css の共通の .menu
test('アカウントのメニュー: 縦に収まらない時は中でスクロールし、右端に寄せて画面の幅で切れない', () => {
  const v = readFileSync(SRC + 'components/AccountMenu.vue', 'utf8')
  const css = readFileSync(SRC + 'style.css', 'utf8')
  const rule = (sel: string) => css.match(new RegExp('\\n' + sel.replace(/[.*]/g, '\\$&') + '\\s*\\{([^}]*)\\}'))?.[1] ?? ''
  assert.match(v, /class="menu"/)
  assert.match(rule('.menu'), /max-height:/)
  assert.match(rule('.menu'), /overflow-y:\s*auto/)
  assert.match(rule('.menu'), /right:\s*0/)
  assert.match(rule('.menu'), /max-width:\s*calc\(100vw/)
  // 上のバーと、枠の外の画面の見出しに置かれる。id を決め打ちにしない（共通の disclosure.ts で useId() を使う）
  assert.doesNotMatch(v, /id="acct-menu"/)
  assert.match(v, /<DisclosureMenu\b/)
  assert.match(readFileSync(SRC + 'composables/disclosure.ts', 'utf8'), /useId\(\)/)
})
