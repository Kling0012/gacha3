import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { allFiles, capName, guideOpenAt, SHARE_LINK_NOTE } from '../src/domain/files.ts'
import type { FileItem, FileQuery } from '../src/api/types.ts'

test('allFiles: 201 件目以降も読む（#132）', async () => {
  const all = Array.from({ length: 306 }, (_, i) => ({ id: i + 1, original_name: `f${i + 1}` }) as FileItem)
  const calls: FileQuery[] = []
  const got = await allFiles(async (q) => {
    calls.push(q)
    const size = Math.min(q.page_size ?? 50, 200), page = q.page ?? 1
    return { items: all.slice((page - 1) * size, page * size), total: all.length, page, page_size: size, pages: Math.ceil(all.length / size), summary: {} as never }
  }, { search: 'x' })
  assert.equal(got.length, 306)
  assert.equal(got[200].id, 201)
  assert.deepEqual(calls.map((c) => c.page), [1, 2])
  assert.equal(calls[0].search, 'x')
})

const filesTpl = () => readFileSync(new URL('../src/components/account/FilesTab.vue', import.meta.url), 'utf8').match(/<template>([\s\S]*)<\/template>/)?.[1] ?? ''

// 新しいデザインのモック（2026-11-28）の文に合わせる: 共有リンクの案内は「ファイル景品のしくみ」の中、テキストの景品の案内の後
test('共有リンクの案内は「ファイル景品のしくみ」の中に、テキストの景品の案内の次に出す', () => {
  const tpl = filesTpl()
  const guide = tpl.indexOf('ファイル景品のしくみ'), text = tpl.indexOf('テキストの景品は無制限'), note = tpl.indexOf('SHARE_LINK_NOTE.body'), tools = tpl.indexOf('fl-tools')
  assert.ok(guide > 0 && guide < text && text < note && note < tools, 'しくみ → テキストの景品 → 共有リンク → 絞り込みの順')
  assert.equal(SHARE_LINK_NOTE.title, '共有リンクも利用できます。')
  assert.match(SHARE_LINK_NOTE.body, /容量が足りないときや大きなファイル/)
  assert.match(SHARE_LINK_NOTE.body, /Google ドライブ・Dropbox・OneDrive などの共有リンクをテキストの景品にできます。$/)
  for (const t of Object.values(SHARE_LINK_NOTE)) assert.doesNotMatch(t, /（/)
})

test('ファイルの画面: 見出しにアップロード、使用容量・絞り込み・カードの順。絞り込みは件数に関係なく出す', () => {
  const tpl = filesTpl()
  const ph = tpl.indexOf('class="ph"'), up = tpl.indexOf("'アップロード'"), meter = tpl.indexOf('使用容量'), tools = tpl.indexOf('fl-tools'), cards = tpl.indexOf('class="card ftile"')
  assert.ok(ph >= 0 && ph < up && up < meter && meter < tools && tools < cards)
  assert.match(tpl, /\n    <div class="card toolbar fl-tools" role="search"[^>]*>/)
  assert.doesNotMatch(tpl.match(/<div class="card toolbar fl-tools"[^>]*>/)![0], /v-if|v-show/)
  // 容量の上限が読めない時は棒を出さない（上限を決めつけない）
  assert.match(tpl, /<span v-if="pct != null" class="meter-bar"/)
})

test('capName: 使用容量の説明のプランの呼び方', () => {
  assert.equal(capName(0), '無料プラン')
  assert.equal(capName(300), '300 円プラン')
  assert.equal(capName(500), '500 円プラン')
})

test('「ファイル景品のしくみ」の既定は、狭い画面でだけ畳む（768px 以上は元の動き）', () => {
  const vue = readFileSync(new URL('../src/components/account/FilesTab.vue', import.meta.url), 'utf8')
  assert.match(vue, /guideOpenAt\(/, '幅で既定を決める guideOpenAt を通す')
  assert.match(vue, /innerWidth <= 767/, '767px 以下を狭い画面とする')
})

test('しくみの見出しに補足の札を増やさない（3 ステップ は出さない）', () => {
  const vue = readFileSync(new URL('../src/components/account/FilesTab.vue', import.meta.url), 'utf8')
  assert.doesNotMatch(vue, /3 ステップ/)
  assert.doesNotMatch(vue, /fg-count/)
})

test('guideOpenAt: 閉じた記録は PC でも狭い画面でも効く。記録が無ければ狭い画面だけ畳む', () => {
  assert.equal(guideOpenAt(null, false), true)
  assert.equal(guideOpenAt(null, true), false)
  assert.equal(guideOpenAt('closed', false), false)
  assert.equal(guideOpenAt('closed', true), false)
  assert.equal(guideOpenAt('open', true), true)
})
