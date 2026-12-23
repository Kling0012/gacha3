// 参加者・履歴の画面を新しいデザインのモック（docs/design/mock の members・member・history、2026-11-28）に合わせる。
// 道具（検索・絞り込み・並べ替え）は 1 人目から同じ形で出す。pt は「付与」でなく「記録」と呼ぶ（利用者 2026-11-28「PT付与じゃなくて記録に変える」）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')
const tpl = (p: string) => (read(p).match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '').replace(/<!--[\s\S]*?-->/g, '')
const FILES = ['views/people/People.vue', 'views/people/PersonDetail.vue', 'components/account/DrawLog.vue', 'views/account/AllHistory.vue', 'components/account/TargetsTab.vue', 'views/account/TargetDetail.vue']

test('people.css: モックの刻み（--s1〜・--r-*）を使わず、ほかのグループとぶつからないよう pe- を付ける', () => {
  const css = read('styles/people.css')
  assert.doesNotMatch(css, /var\(--s\d+\)|var\(--r-(sm|md|lg)\)/)
  assert.doesNotMatch(css, /#[0-9a-f]{3,6}\b/i)
  const sels = [...css.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(/(^|[\s,{}])\.([a-z][\w-]*)/g)].map((m) => m[2])
  const own = new Set(['card', 'fchip', 'field', 'btn', 'num', 'grow', 'ok', 'hot', 'bad', 'plus', 'off', 'three'])
  assert.deepEqual([...new Set(sels.filter((s) => !s.startsWith('pe-') && !own.has(s)))], [])
})

test('pt は「付与」と書かない', () => {
  for (const f of FILES) assert.ok(!read(f).includes('付与'), f)
})

test('参加者: 見出しは .ph、追加のカードと名簿のカード。検索・並べ替え・参加したイベントは数にかかわらず出す', () => {
  const t = tpl('views/people/People.vue')
  assert.match(t, /<header class="ph">[\s\S]*?<h1>参加者<\/h1>[\s\S]*?class="ph-lead"/)
  assert.ok(t.indexOf('参加者を追加') < t.indexOf('id="ml-h"'))
  const bar = t.match(/<div class="toolbar"[^>]*>[\s\S]*?<\/div>/)?.[0] ?? ''
  assert.ok(bar, '絞り込みの帯がある')
  assert.ok(!/<div class="toolbar"[^>]*v-if/.test(t), '帯は数で隠さない')
  for (const w of ['名前で検索', '並べ替え', '参加したイベント']) assert.ok(bar.includes(w), w)
  assert.ok(t.includes('pt をまとめて記録'), 'まとめて記録は残す')
  assert.ok(read('views/people/People.vue').includes('api.ptBulk('))
})

test('参加者の詳細: 見出しに pt を記録・この人で実行、数字のカード 4 枚、切り替え 4 つ、受け取りリンク・Discord・アーカイブの順', () => {
  const t = tpl('views/people/PersonDetail.vue')
  assert.match(t, /<header class="ph">[\s\S]*?pt を記録[\s\S]*?この人で実行[\s\S]*?<\/header>/)
  assert.equal((t.match(/class="card pe-stat"/g) ?? []).length, 4)
  for (const w of ['残り pt', '抽選した回数', '使った pt', '受け取る景品']) assert.ok(t.includes(w), w)
  const order = ['イベントごと<span', '抽選の記録<span', 'pt の動き<span', '当たった景品<span', 'id="lk-h"', 'id="md-h"', 'id="mx-h"'].map((w) => t.indexOf(w))
  assert.ok(order.every((x, i) => x >= 0 && (i === 0 || x > order[i - 1])), String(order))
  assert.ok(t.includes('<DrawLog') && t.includes('scope="person"'), '抽選の記録は共通の部品')
})

test('参加者の詳細: 宣言より前の ref を immediate の watch で触らない（真っ白になった不具合）', () => {
  const sc = read('views/people/PersonDetail.vue').match(/<script[^>]*>([\s\S]*?)<\/script>/)![1]
  const w = sc.indexOf('{ immediate: true }')
  for (const r of [...sc.matchAll(/^const (\w+) = ref/gm)].map((m) => m[1])) assert.ok(sc.indexOf(`const ${r} = ref`) < w, r)
})

test('履歴: 全部・イベントの中・参加者の詳細は同じ部品 DrawLog。絞り込み・3 つの表示・日ごと・行の操作', () => {
  assert.match(tpl('views/account/AllHistory.vue'), /<DrawLog[^>]*scope="all"/)
  assert.match(tpl('components/account/HistoryTab.vue'), /<DrawLog[^>]*scope="event"/)
  const t = tpl('components/account/DrawLog.vue')
  for (const w of ['検索', 'イベント', '参加者', '期間', 'ガチャ', '等級', '状態', 'ハズレを除く', '抽選単位', '景品単位', '集計', 'dayLabel(', '受け取りリンクをコピー', 'の抽選を直す', 'の抽選を取り消す', '参加者別 CSV', '明細 CSV']) assert.ok(t.includes(w), w)
})

test('イベントの中の参加者: 追加のカード・名簿のカード（検索・並べ替え・絞り込み）・行の Discord とリンク、表は使わない', () => {
  const t = tpl('components/account/TargetsTab.vue')
  assert.ok(t.indexOf('参加者を追加') < t.indexOf('id="tg-l-h"'))
  for (const w of ['名前で検索', '並べ替え', '未開封だけ', 'pt の残高がある人', 'リアグが当たった人', 'の Discord の送り先', 'の受け取りリンクをコピー', 'アーカイブした参加者']) assert.ok(t.includes(w), w)
  assert.ok(!t.includes('<table'), '表でなく行の一覧')
})

test('イベントの中の参加者 1 人: 見出し・数字のカード・受け取りリンク・当たった景品・個別の景品・名前の変更・アーカイブ', () => {
  const t = tpl('views/account/TargetDetail.vue')
  assert.match(t, /<header class="ph">/)
  const order = ['class="pe-stats two"', 'id="lk-h"', 'id="won-h"', 'id="cm-h"', '名前の変更', 'id="mx-h"'].map((w) => t.indexOf(w))
  assert.ok(order.every((x, i) => x >= 0 && (i === 0 || x > order[i - 1])), String(order))
  for (const w of ['リンクをコピー', '新しいリンクを発行', '個別に景品を追加']) assert.ok(t.includes(w), w)
})

test('イベントの中の参加者 1 人: すべてのイベントをまとめたリンクは新しくならないことを、メンバーのページがある時だけ知らせる（#498）', () => {
  const t = tpl('views/account/TargetDetail.vue')
  assert.match(t, /<div v-if="t\?\.listener_id" class="pe-act">\s*<p[^>]*>すべてのイベントをまとめたリンクは新しくなりません。[^<]*<\/p>\s*<RouterLink class="btn" :to="`\/listeners\/\$\{t\.listener_id\}`">メンバーのページを開く<\/RouterLink>/)
})

test('日ごとの見出しは括弧を使わない', async () => {
  const { dayLabel } = await import('../src/domain/historyDraws.ts')
  const now = new Date('2026-11-28T12:00:00')
  assert.equal(dayLabel('2026-11-28T09:00:00', now), '今日 · 11/28 土曜')
  assert.equal(dayLabel('2026-11-27T09:00:00', now), '昨日 · 11/27 金曜')
  assert.equal(dayLabel('2025-01-05T09:00:00', now), '2025/1/5 日曜')
})

// #402: スマホ横は高さが無く、重ねて開く「ガチャを選ぶ」の欄が文書の下を越えて、末尾が下のタブの裏に入っていた。
// 高さの無い画面では欄を流れの中に置き、ページの下の余白で下のタブより上まで送れるようにする（run.css の .trial-bar と同じ境目）
test('高さの無い画面では「ガチャを選ぶ」の欄を流れの中に置く', () => {
  assert.match(read('styles/people.css'), /@media \(max-height: 499px\) \{ \.pe-chips \.pe-menu \{ position: static;[^}]*\} \}/)
  assert.match(tpl('components/account/DrawLog.vue'), /<div class="pe-chips">[\s\S]*<DisclosureMenu[^>]*class="pe-pick"[^>]*panel-class="pe-menu"/)
})
