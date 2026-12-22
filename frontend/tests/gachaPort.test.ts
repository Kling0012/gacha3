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
  assert.match(t, /<Teleport[^>]*to="#bar-acts"[\s\S]*?既存のガチャを取り込む[\s\S]*?新しいガチャ[\s\S]*?<\/Teleport>/)
  // 絞り込みで 0 件の時は外すボタン
  assert.match(t, /絞り込みを外す/)
})

test('「既存のガチャを取り込む」は取り込むシートを開き、コピーは「新しいガチャ」の「コピーする」に残る（#356）', () => {
  const t = tpl('components/account/SetsTab.vue')
  assert.equal(t.match(/imp\?\.open\(\)/g)?.length, 2, '見出しの帯と空の時の 2 か所')
  assert.match(t, /<ImportSheet ref="imp"[^>]*@done="imported"/)
  // 取り込んだ後のフォーカスは上の帯の取り込むボタンへ。sh.close() は同期で閉じるので close 待ちは不要
  assert.match(t, /<button ref="impBtn" class="btn g-copy"/)
  const imp = read('components/account/ImportSheet.vue')
  assert.doesNotMatch(imp, /addEventListener\('close'/)
  assert.match(imp, /sh\.close\(\)[\s\S]*emit\('done'\)/)
  assert.match(tpl('components/account/CreateSheet.vue'), /value="copy" \/>コピーする/)
})

test('ガチャ一覧の並べ替え: 手動が既定、上へ・下へは名前つき、絞り込み中は動かせない（#356）', () => {
  const s = read('components/account/SetsTab.vue')
  assert.match(s, /const sort = ref<SetSort>\('own'\)/)
  assert.match(s, /\{ k: 'own', label: '手動' \}, \{ k: 'last', label: '最近実行した順' \}, \{ k: 'new', label: '作成順' \}, \{ k: 'name', label: '名前順' \}/)
  assert.match(s, /const movable = computed\(\(\) => !!draft\.value && !narrowed\.value\)/)
  const t = tpl('components/account/SetsTab.vue')
  // 並べ替えの間は並びを手動に固定する
  assert.match(t, /<select v-model="sort" :disabled="!!draft">/)
  // キャンセル・保存の後はフォーカスを「並べ替える」へ戻し、一覧を読み直す
  assert.match(t, /<button ref="ordBtn" class="fchip"/)
  assert.match(t, /@click="endOrd">キャンセル/)
  assert.match(s, /async function endOrd\(\) \{ draft\.value = null; ordBtn\.value\?\.focus\(\); await load\(\) \}/)
  assert.match(t, /:aria-pressed="!!draft" @click="toggleOrd"/)
  assert.match(t, /:aria-label="`「\$\{s\.name\}」を上へ`" :disabled="!movable \|\| i === 0"/)
  assert.match(t, /:aria-label="`「\$\{s\.name\}」を下へ`" :disabled="!movable \|\| i === shown\.length - 1"/)
  assert.match(s, /api\.reorderSets\(props\.pid, fullOrder\(/)
  // 一覧はサーバーの順のまま（回す画面・公開ページも同じ順になる）
  const list = read('api/http.ts').match(/async listSets\(pid\) \{[\s\S]*?\n {2}\},/)?.[0] ?? ''
  assert.ok(list && !list.includes('.sort('), 'listSets で並べ直さない')
})

test('ガチャの中身: 見出しに実行、左に景品と排出率、右に天井・排出率の目安・置き場所（ログインあり・なしで同じ形）', () => {
  for (const f of ['views/account/SetEdit.vue', 'views/GachaEdit.vue']) {
    const t = tpl(f)
    assert.match(t, /<header class="ph">[\s\S]*?>実行<\/RouterLink>[\s\S]*?<\/header>/, `${f}: 見出しの実行`)
    const left = t.slice(t.indexOf('class="card ge-pz"'), t.indexOf('class="ge-side"'))
    for (const w of ['景品と排出率', '景品を追加', '等級を編集', '排出率をまとめて変更', '景品の名前で検索', 'class="ge-grp"', '<PasteRows']) assert.ok(left.includes(w), `${f}: 左に ${w}`)
    const right = t.slice(t.indexOf('class="ge-side"'))
    const order = ['>天井<', '<RateSim', '>置き場所<'].map((w) => right.indexOf(w))
    assert.ok(order.every((i, k) => i > 0 && (k === 0 || i > order[k - 1])), `${f}: 右は天井・目安・置き場所の順`)
    // モックに無い設定は右の列の畳んだ欄に残す
    for (const w of ['まとめ買い', '配ポス特典', 'コンプ', '引き方・在庫', 'レアリティ']) assert.match(right, new RegExp(`<summary>${w}`), `${f}: ${w}`)
  }
  const s = tpl('views/account/SetEdit.vue')
  for (const w of ['<summary>排出率の公開', '<summary>説明', '<MenuImage', '<FilePicker', '複製して追加']) assert.ok(s.includes(w), `SetEdit: ${w}`)
})

test('等級の札: box はモックの枠つきの札、ハズレ・等級なしも札にする。既定は今の点の札のまま', () => {
  const t = tpl('components/Rarity.vue')
  assert.match(t, /class="rar rar-lose">ハズレ/)
  assert.match(t, /class="rar rar-none">等級なし/)
  assert.match(t, /v-else-if="name" class="chip"/)
  const css = read('styles/gacha.css')
  assert.match(css, /\n\.rar \{[^}]*border: 1\.5px solid currentColor/)
})
