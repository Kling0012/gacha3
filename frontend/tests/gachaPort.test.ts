// ガチャの画面（一覧・中身・実行）を新しいデザインのモック（docs/design/mock、2026-11-28）に合わせる。
// 道具は数で出し分けない・バックエンドに無い物は出さない・下に留まる物が重ならない、を見る
import { fileURLToPath } from 'node:url'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const SRC = fileURLToPath(new URL('../src/', import.meta.url))
const read = (p: string) => readFileSync(SRC + p, 'utf8')
const tpl = (p: string) => (read(p).match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '').replace(/<!--[\s\S]*?-->/g, '')

test('ガチャ一覧: 検索・並べ替え・状態の札は 1 個目から同じ形で出す（PC だけ・数で出し分けない）', () => {
  const t = tpl('components/account/SetsTab.vue')
  const tools = t.indexOf('class="card toolbar g-tools"')
  assert.ok(tools > 0, '道具のカード')
  assert.doesNotMatch(t, /v-if="wide/, 'PC だけにしない')
  assert.doesNotMatch(t, /\.length\s*>\s*[1-9]/, '数で出し分けない')
  assert.match(t, /type="search"/)
  assert.match(t, /class="fchip"[^>]*:aria-pressed/)
  // 状態はバックエンドの 3 つ（有効・下書き・終了）とすべて
  const s = read('components/account/SetsTab.vue')
  for (const w of ["'すべて'", "'有効'", "'下書き'", "'終了'"]) assert.ok(s.includes(w), w)
})

test('ガチャ一覧: カードに名前・状態・景品の中身・数字。主な操作は見出しの帯へ', () => {
  const t = tpl('components/account/SetsTab.vue')
  assert.match(t, /class="card gcard"/)
  assert.match(t, /class="gc-prizes"/)
  assert.match(t, /<Rarity box /)
  assert.match(t, /class="gc-stats"/)
  assert.match(t, /<Teleport[^>]*to="#bar-acts"[\s\S]*?既存のガチャをコピー[\s\S]*?新しいガチャ[\s\S]*?<\/Teleport>/)
  // 絞り込みで 0 件の時は外すボタン
  assert.match(t, /絞り込みを外す/)
})

test('作るシート: 「既存のガチャをコピー」からは「コピーする」で開く', () => {
  const s = read('components/account/CreateSheet.vue')
  assert.match(s, /function open\(t: 'new' \| 'preset' \| 'copy' = 'new'\)/)
  assert.match(tpl('components/account/SetsTab.vue'), /sheet\?\.open\('copy'\)/)
})

test('等級の札: box はモックの枠つきの札、ハズレ・等級なしも札にする。既定は今の点の札のまま', () => {
  const t = tpl('components/Rarity.vue')
  assert.match(t, /class="rar rar-lose">ハズレ/)
  assert.match(t, /class="rar rar-none">等級なし/)
  assert.match(t, /v-else-if="name" class="chip"/)
  const css = read('styles/gacha.css')
  assert.match(css, /\n\.rar \{[^}]*border: 1\.5px solid currentColor/)
})
