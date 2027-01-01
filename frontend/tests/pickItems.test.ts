import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { buildPickItems } from '../src/domain/pickItems.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')
beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

test('buildPickItems: listener_id がある・null・未設定のいずれでも重複しない', () => {
  const targets = [
    { id: 1, name: 'あかり', listener_id: 101 },
    { id: 2, name: 'はるか', listener_id: null },
    { id: 3, name: 'みお' },
  ]
  const people = [
    { id: 101, name: 'あかり（別名）', project_ids: [10] }, // listener_id で一致
    { id: 102, name: 'はるか', project_ids: [10, 20] }, // listener_id が null だが名前で一致
    { id: 103, name: 'みお', project_ids: [20] }, // listener_id 未設定だが名前で一致
    { id: 104, name: 'そら', project_ids: [20, 30] }, // 他イベントの人
    { id: 105, name: 'りく', project_ids: [] }, // イベント名なし
  ]
  const projectNames = new Map([[10, '春イベント'], [20, '夏イベント'], [30, '秋イベント']])
  const items = buildPickItems(targets, people, projectNames)
  assert.deepEqual(items, [
    { id: 1, name: 'あかり' },
    { id: 2, name: 'はるか' },
    { id: 3, name: 'みお' },
    { id: 'l104', name: 'そら', sub: '夏イベント・秋イベント' },
    { id: 'l105', name: 'りく', sub: 'ほかのイベント' },
  ])
})

test('buildPickItems: 全角半角・空白・大文字小文字を揃えて重複を除く', () => {
  const targets = [
    { id: 1, name: 'ミルク ちゃん', listener_id: null },
    { id: 2, name: 'Alice', listener_id: undefined },
  ]
  const people = [
    { id: 201, name: 'ﾐﾙｸ　ちゃん', project_ids: [20] },
    { id: 202, name: 'ａｌｉｃｅ', project_ids: [20] },
    { id: 203, name: 'Bob', project_ids: [20] },
  ]
  const items = buildPickItems(targets, people, new Map([[20, '別イベント']]))
  assert.deepEqual(items, [
    { id: 1, name: 'ミルク ちゃん' },
    { id: 2, name: 'Alice' },
    { id: 'l203', name: 'Bob', sub: '別イベント' },
  ])
})

test('buildPickItems: 空の名前があっても他の有効な人を誤って除外しない', () => {
  const targets = [
    { id: 1, name: '   ', listener_id: null },
    { id: 2, name: 'こはる', listener_id: null },
  ]
  const people = [
    { id: 301, name: '　', project_ids: [20] },
    { id: 302, name: 'ゆい', project_ids: [20] },
  ]
  const items = buildPickItems(targets, people, new Map([[20, '別イベント']]))
  assert.deepEqual(items, [
    { id: 1, name: '   ' },
    { id: 2, name: 'こはる' },
    { id: 'l301', name: '　', sub: '別イベント' },
    { id: 'l302', name: 'ゆい', sub: '別イベント' },
  ])
})

test('mock: listTargets / createTarget は listener_id を返し、listPeople と重複しない', async () => {
  const projects = await api.myProjects()
  const pid = projects[0].id
  const targets = await api.listTargets(pid)
  assert.ok(targets.length > 0)
  for (const t of targets) assert.equal(t.listener_id, t.id)

  const created = await api.createTarget(pid, '新規テストさん', null)
  assert.equal(created.listener_id, created.id)

  const allTargets = await api.listTargets(pid)
  const people = await api.listPeople()
  const projectNames = new Map(projects.map((p) => [p.id, p.name]))
  const items = buildPickItems(allTargets, people, projectNames)
  assert.equal(items.length, allTargets.length, '同一イベントのみのデモでは既存参加者が重複しない')
  assert.ok(items.every((x) => typeof x.id === 'number'))
})
