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

test('アカウントのメニュー: 縦に収まらない時は中でスクロールし、左のメニューの幅で切れない', () => {
  const v = readFileSync(SRC + 'components/AccountMenu.vue', 'utf8')
  const css = v.match(/<style[^>]*>([\s\S]*?)<\/style>/)?.[1] ?? ''
  const rule = (sel: string) => css.match(new RegExp(sel.replace(/[.*]/g, '\\$&') + '\\s*\\{([^}]*)\\}'))?.[1] ?? ''
  assert.match(rule('.acct-menu'), /max-height:/)
  assert.match(rule('.acct-menu'), /overflow-y:\s*auto/)
  assert.match(rule('.wide .acct-menu'), /right:\s*0/)
  assert.match(rule('.wide .acct-menu'), /min-width:\s*0/)
  // 同じ画面に 2 つ置かれる（見出しと左のメニュー、左のメニューと「その他」）ので id を重ねない
  assert.doesNotMatch(v, /id="acct-menu"/)
})
