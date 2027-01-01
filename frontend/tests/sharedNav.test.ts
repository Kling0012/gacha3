// 配信者の画面の枠のメニュー（2026-11-28 の新しいデザイン）: 上のバーの共通のメニュー・イベントの中のメニュー・アカウントのメニュー
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { accountMenu, adminNav, eventMore, eventNav, eventTabs, globalNav, navCurrent } from '../src/domain/sharedNav.ts'

const labels = (xs: { to: string; label: string }[]) => xs.map((i) => [i.to, i.label])

test('上のバーの共通のメニュー: イベント・全メンバー・ファイル・全履歴・配信予定の順（全部のイベントのガチャの一覧は無いので出さない）', () => {
  assert.deepEqual(labels(globalNav()), [['/p', 'イベント'], ['/listeners', '全メンバー'], ['/files', 'ファイル'], ['/history', '全履歴'], ['/schedule', '配信予定']])
  const sc = globalNav()[4]
  assert.equal(navCurrent(sc, '/schedule'), 'page')
  assert.equal(navCurrent(sc, '/p/3'), undefined)
})

test('共通のメニューとイベントの中のメニューで同じ名前が重ならない', () => {
  const gLabels = new Set(globalNav().map((i) => i.label))
  for (const e of eventNav(7)) assert.ok(!gLabels.has(e.label), `重複ラベル: ${e.label}`)
})

test('参加者に切り替えている時は配信予定を出さない（ほかの共通のメニューは今のまま）', () => {
  assert.deepEqual(globalNav(true).map((i) => i.to), ['/p', '/listeners', '/files', '/history'])
})

test('上のバーの履歴は全部のイベントの履歴だけ（イベントの中の履歴はイベント）', () => {
  const [ev, , , hi] = globalNav()
  assert.equal(navCurrent(hi, '/history'), 'page')
  assert.equal(navCurrent(hi, '/p/3/history'), undefined)
  assert.equal(navCurrent(ev, '/p/3/history'), 'true')
})

test('上のバーの共通のメニュー: 一覧は "page"、イベントの中・参加者の詳しい所は "true"', () => {
  const [ev, li, fi] = globalNav()
  assert.equal(navCurrent(ev, '/p'), 'page')
  for (const p of ['/p/3', '/p/3/sets', '/p/3/g/5/run', '/p/3/t/9']) assert.equal(navCurrent(ev, p), 'true', p)
  assert.equal(navCurrent(ev, '/pp/3'), undefined)
  assert.equal(navCurrent(ev, '/projects'), undefined)
  assert.equal(navCurrent(li, '/listeners'), 'page')
  assert.equal(navCurrent(li, '/listeners/4'), 'true')
  assert.equal(navCurrent(fi, '/files'), 'page')
  assert.equal(navCurrent(fi, '/p/3'), undefined)
})

test('イベントの中のメニュー: ダッシュボード・ガチャ・ガチャ実行・イベント参加者・イベント履歴・設定の順', () => {
  assert.deepEqual(labels(eventNav(7)), [
    ['/p/7', 'ダッシュボード'], ['/p/7/sets', 'ガチャ'], ['/p/7/run', 'ガチャ実行'], ['/p/7/targets', 'イベント参加者'], ['/p/7/history', 'イベント履歴'], ['/p/7/settings', '設定'],
  ])
})

test('イベントの中のメニュー: 今いる所（ガチャの中身はガチャ、その実行はガチャ実行、参加者の詳しい所はイベント参加者）', () => {
  const [dash, sets, run, targets, hist, set] = eventNav(7)
  assert.equal(navCurrent(dash, '/p/7'), 'page')
  assert.equal(navCurrent(dash, '/p/7/sets'), undefined)
  assert.equal(navCurrent(sets, '/p/7/sets'), 'page')
  assert.equal(navCurrent(sets, '/p/7/g/2'), 'true')
  assert.equal(navCurrent(sets, '/p/7/g/2/run'), undefined)
  assert.equal(navCurrent(run, '/p/7/run'), 'page')
  assert.equal(navCurrent(run, '/p/7/g/2/run'), 'true')
  assert.equal(navCurrent(targets, '/p/7/t/4'), 'true')
  assert.equal(navCurrent(hist, '/p/7/history'), 'page')
  assert.equal(navCurrent(set, '/p/7/settings'), 'page')
  // ほかのイベントのページは今いる所にしない
  assert.equal(navCurrent(sets, '/p/8/g/2'), undefined)
  assert.equal(navCurrent(run, '/p/8/g/2/run'), undefined)
})

test('狭い画面の下のタブ: ホーム・ガチャ・ガチャ実行の 3 つ、残りは「その他」', () => {
  assert.deepEqual(eventTabs(7).map((i) => i.tab ?? i.label), ['ホーム', 'ガチャ', 'ガチャ実行'])
  assert.deepEqual(eventMore(7).map((i) => i.label), ['イベント参加者', 'イベント履歴', '設定'])
})

const M = (o: Partial<{ admin: boolean; billing: boolean; viewer: boolean }> = {}) => accountMenu({ admin: false, billing: false, viewer: false, ...o })

test('アカウントのメニュー: アカウントの設定・配信者欄・Discord・受け取った景品。課金のある設置はプラン・デザインも', () => {
  assert.deepEqual(labels(M()), [['/settings', 'アカウントの設定'], ['/settings/profile', '配信者欄'], ['/discord', 'Discord'], ['/me', '受け取った景品']])
  assert.deepEqual(M({ billing: true }).map((i) => i.label), ['アカウントの設定', 'プラン', 'デザイン', '配信者欄', 'Discord', '受け取った景品'])
})

test('アカウントのメニュー: 運営の画面はサイト管理者にだけ、一番下に', () => {
  assert.ok(!M().some((i) => i.to === '/admin'))
  const a = M({ admin: true, billing: true })
  assert.deepEqual(a.at(-1)!.label, '運営の画面')
  assert.ok(a.at(-1)!.match('/admin') && a.at(-1)!.match('/admin/discord') && !a.at(-1)!.match('/administrator'))
})

test('アカウントのメニュー: 参加者に切り替えている時は配信者のページ（プラン・デザイン・配信者欄・Discord）を出さない', () => {
  assert.deepEqual(M({ billing: true, viewer: true }).map((i) => i.label), ['アカウントの設定', '受け取った景品'])
  assert.deepEqual(M({ billing: true, viewer: true, admin: true }).map((i) => i.label), ['アカウントの設定', '受け取った景品', '運営の画面'])
})

test('アカウントのメニュー: 今いるページの判定', () => {
  const [st, pf, dc] = M()
  assert.ok(pf.match('/settings/profile') && !st.match('/settings/profile'))
  assert.ok(st.match('/settings/account') && st.match('/settings/login'))
  assert.ok(dc.match('/discord') && dc.match('/discord/callback') && !dc.match('/p/1/discord'))
})

test('サイト管理の中のタブ: ユーザー・招待・Discord', () => {
  assert.deepEqual(labels(adminNav), [['/admin', 'ユーザー'], ['/admin/invites', '招待'], ['/admin/discord', 'Discord']])
})
