import { test } from 'node:test'
import assert from 'node:assert/strict'
import { sharedNav, sharedTop } from '../src/domain/sharedNav.ts'

test('入る前のメニュー: プロジェクト一覧・メンバー・景品ファイル・Discord（Bot の有無に関わらず Discord を出す）', () => {
  const items = sharedNav()
  assert.deepEqual(items.map((i) => [i.to, i.label]), [['/p', 'プロジェクト一覧'], ['/listeners', 'メンバー'], ['/files', '景品ファイル'], ['/discord', 'Discord']])
  assert.deepEqual(sharedTop.slice(0, 4), items.map((i) => i.to))
})
test('入る前のメニュー: 今いるページの判定', () => {
  const [pj, li, , dc] = sharedNav()
  assert.ok(pj.match('/p') && !pj.match('/p/1'))
  assert.ok(li.match('/listeners/3'))
  assert.ok(dc.match('/discord') && dc.match('/discord/callback') && !dc.match('/p/1/discord'))
})
test('入る前のメニュー: サイト管理は管理者にだけ一番下に', () => {
  assert.ok(!sharedNav().some((i) => i.to === '/admin'))
  const a = sharedNav(true)
  assert.deepEqual(a.map((i) => i.label), ['プロジェクト一覧', 'メンバー', '景品ファイル', 'Discord', 'サイト管理'])
  assert.ok(a[4].match('/admin') && a[4].match('/admin/discord') && sharedTop.includes('/admin'))
  assert.deepEqual(a[4].children!.map((i) => [i.to, i.label]), [['/admin', 'ユーザー'], ['/admin/invites', '招待'], ['/admin/discord', 'Discord']])
  assert.ok(sharedTop.includes('/admin/invites') && sharedTop.includes('/admin/discord'))
})
