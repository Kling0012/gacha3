// 週間予定の画像（#392）: 描く行の数・「ほか N 件」・プランごとのロゴの有無・非公開と休みを描かない
import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { Occurrence } from '../src/api/types.ts'
import type { CardDesign } from '../src/api/paid.ts'
import { SCHEDULE_LAYOUT, drawScheduleCard, scheduleCardOpts, schedulePut, scheduleRows, withoutSchedule } from '../src/domain/scheduleCard.ts'

const occ = (date: string, title: string, over: Partial<Occurrence> = {}): Occurrence =>
  ({ schedule_id: 1, title, kind: 'weekly', date, starts_at: `${date}T21:00:00+09:00`, ends_at: `${date}T22:00:00+09:00`, is_public: true, skipped: false, ...over })
const DAYS = ['2026-12-07', '2026-12-08', '2026-12-09', '2026-12-10', '2026-12-11', '2026-12-12', '2026-12-13']
const week = (per: number) => DAYS.flatMap((d) => Array.from({ length: per }, (_, i) => occ(d, `${d}の${i}`)))
const kinds = (rows: { kind: string }[]) => rows.map((r) => r.kind)
const items = (rows: { kind: string }[]) => rows.filter((r) => r.kind === 'item').length

test('日の見出しと回の行。非公開と休みは入らず、その日に出す回が無ければ見出しも出さない', () => {
  const rows = scheduleRows([
    occ('2026-12-07', '雑談'), occ('2026-12-07', '内緒', { is_public: false }), occ('2026-12-08', 'お休み', { skipped: true }),
    occ('2026-12-09', '裏方', { is_public: false }), occ('2026-12-10', '歌', { ends_at: '2026-12-11T01:00:00+09:00' }),
  ], 'tall')
  assert.deepEqual(rows, [
    { kind: 'day', text: '12/7 月' }, { kind: 'item', text: '雑談', time: '21:00〜22:00' },
    { kind: 'day', text: '12/10 木' }, { kind: 'item', text: '歌', time: '21:00〜翌01:00' },
  ])
})

test('毎日 1 回の週はどの形でも全部入る（見出し 7・回 7）', () => {
  for (const ratio of ['wide', 'tall', 'square'] as const) {
    const rows = scheduleRows(week(1), ratio)
    assert.deepEqual([rows.filter((r) => r.kind === 'day').length, items(rows), kinds(rows).includes('more')], [7, 7, false], ratio)
  }
})

test('入りきらない週は入る数まで出して、残りの回を「ほか N 件」の 1 行にする', () => {
  for (const ratio of ['wide', 'tall', 'square'] as const) {
    const { cols, perCol } = SCHEDULE_LAYOUT[ratio]
    const rows = scheduleRows(week(3), ratio)
    assert.ok(rows.length <= cols * perCol && rows.length >= cols * perCol - 1, `${ratio} ${rows.length}`)
    assert.deepEqual(rows.at(-1), { kind: 'more', text: `ほか ${21 - items(rows)} 件` }, ratio)
    // 「ほか」の前に回の無い見出しを残さない
    assert.equal(rows.at(-2)?.kind, 'item', ratio)
  }
  assert.equal(scheduleRows(week(3), 'square').at(-1)?.text, 'ほか 12 件')
})

test('ちょうど入る数なら「ほか」は出さない', () => {
  const { perCol } = SCHEDULE_LAYOUT.square
  const one = Array.from({ length: perCol - 1 }, (_, i) => occ('2026-12-07', `回${i}`))
  assert.deepEqual([scheduleRows(one, 'square').length, scheduleRows(one, 'square').at(-1)?.kind], [perCol, 'item'])
})

test('横は 2 列。列の最後に日の見出しだけを残さず、次の列の頭に送る', () => {
  const { perCol } = SCHEDULE_LAYOUT.wide
  const rows = scheduleRows([...Array.from({ length: perCol - 2 }, (_, i) => occ('2026-12-07', `回${i}`)), occ('2026-12-08', '次の日')], 'wide')
  assert.deepEqual(kinds(rows).slice(perCol - 1), ['gap', 'day', 'item'])
})

const stored = { sched_ratio: 'tall' as const, sched_watermark_show: false, sched_image_url: '/api/design-images/3/file' }

test('無料・300 は残っている値があってもロゴを必ず出し、自分の画像は使わない', () => {
  assert.deepEqual(scheduleCardOpts(stored, false), { ratio: 'tall', watermark: true, imageUrl: null })
  // 課金の無い設置（端末の値）も同じ
  assert.deepEqual(scheduleCardOpts(stored, undefined), { ratio: 'tall', watermark: true, imageUrl: null })
})

test('500 はロゴの表示と自分の画像を設定どおりに', () => {
  assert.deepEqual(scheduleCardOpts(stored, true), { ratio: 'tall', watermark: false, imageUrl: '/api/design-images/3/file' })
  assert.deepEqual(scheduleCardOpts({ ...stored, sched_watermark_show: true, sched_image_url: null }, true), { ratio: 'tall', watermark: true, imageUrl: null })
})

test('描いた画像: ロゴは指定の時だけ。非公開・休み・週の外の回は描かない', async () => {
  let texts: string[] = []
  const ctx = new Proxy({ measureText: (s: string) => ({ width: s.length * 10 }), createLinearGradient: () => ({ addColorStop() {} }), fillText: (s: string) => void texts.push(s) } as Record<string, unknown>,
    { get: (t, k: string) => (k in t ? t[k] : () => {}), set: (t, k: string, v) => { t[k] = v; return true } })
  Object.assign(globalThis, { document: { createElement: () => ({ getContext: () => ctx, toBlob: (cb: (b: Blob) => void) => cb(new Blob()) }) } })
  const list = [occ('2026-12-07', '公開の回'), occ('2026-12-08', '内緒の回', { is_public: false }), occ('2026-12-09', '休みの回', { skipped: true }), occ('2026-12-14', '来週の回')]

  await drawScheduleCard('2026-12-07', list, { ratio: 'wide', watermark: true })
  const all = texts.join('\n')
  assert.match(all, /配信予定/)
  assert.match(all, /12月7日〜12月13日/)
  assert.match(all, /公開の回/)
  assert.match(all, /ガチャボックス/)
  assert.doesNotMatch(all, /内緒の回|休みの回|来週の回/)

  texts = []
  await drawScheduleCard('2026-12-07', list, { ratio: 'wide', watermark: false })
  assert.match(texts.join('\n'), /公開の回/)
  assert.doesNotMatch(texts.join('\n'), /ガチャボックス|pon\.klinglab\.app/)

  // 長い絵文字の題名を縮めても、絵文字を半分に割らない
  texts = []
  await drawScheduleCard('2026-12-07', [occ('2026-12-07', '🎤'.repeat(100)), occ('2026-12-08', `a${'🎤'.repeat(100)}`)], { ratio: 'wide', watermark: false })
  assert.equal(texts.filter((t) => t.endsWith('…')).length, 2)
  assert.doesNotMatch(texts.join('\n'), /\p{Surrogate}/u)
})

// ---- 覚える時に送る形。予定の画像の保存は sched_* だけ（伏せられたカードの既定値を送って上書きしない）
const design: CardDesign = { template: 'ticket', ratio: 'tall', dense: 'C', watermark_show: true, watermark_text: null, image_id: null, image_url: null, use_theme: false, tags: ['IRIAM'],
  sched_ratio: 'wide', sched_watermark_show: true, sched_image_id: null, sched_image_url: null }
const chosen = { ...design, sched_ratio: 'square' as const, sched_watermark_show: false, sched_image_id: 3 }

test('予定の画像の形を覚える時は sched_ratio だけを送る。500 円でない人は 500 円の分を送らない', () => {
  const body = schedulePut({ ...chosen, template: 'ribbon', can_upload_design: false })
  assert.deepEqual(body, { sched_ratio: 'square' })
})

test('500 の人はロゴの表示と画像の選択も送る', () => {
  assert.deepEqual(schedulePut({ ...chosen, can_upload_design: true }), { sched_ratio: 'square', sched_watermark_show: false, sched_image_id: 3 })
})

test('結果のカードの設定の保存は予定の画像の分を送らない（消さない）', () => {
  const body = withoutSchedule(chosen)
  assert.deepEqual(Object.keys(body).filter((k) => k.startsWith('sched_')), [])
  assert.deepEqual([body.template, body.ratio], ['ticket', 'tall'])
})
