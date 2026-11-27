import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import { pickGroups, OTHERS_MAX, RECENT_MAX } from '../src/domain/projectPick.ts'

const mk = (id: number, o: Partial<{ name: string; status: string; pinned: boolean; last_used_at: string | null }> = {}) =>
  ({ id, name: o.name ?? `P${String(id).padStart(3, '0')}`, status: o.status ?? 'active', pinned: o.pinned ?? false, last_used_at: o.last_used_at ?? null })

describe('pickGroups（#352 切り替えの並び）', () => {
  it('ピン留め → 最近使った 5 件 → ほか 40 件まで、残りは数だけ', () => {
    const items = Array.from({ length: 120 }, (_, i) => mk(i + 1, { last_used_at: i < 10 ? new Date(Date.UTC(2026, 10, 27, 0, i)).toISOString() : null }))
    items[50].pinned = true
    items[9].pinned = true // 最近使ってもピン留めが先
    const g = pickGroups(items, null)
    assert.deepEqual(g.pinned.map((p) => p.id), [10, 51])
    assert.deepEqual(g.recent.map((p) => p.id), [9, 8, 7, 6, 5])
    assert.equal(g.recent.length, RECENT_MAX)
    assert.equal(g.others.length, OTHERS_MAX)
    assert.equal(g.hidden, 120 - 2 - 5 - 40)
    const seen = [...g.pinned, ...g.recent, ...g.others].map((p) => p.id)
    assert.equal(new Set(seen).size, seen.length)
  })
  it('アーカイブは出さないが、いま開いている物は出す', () => {
    const items = [mk(1), mk(2, { status: 'archived' }), mk(3, { status: 'archived' })]
    assert.deepEqual(pickGroups(items, null).others.map((p) => p.id), [1])
    assert.deepEqual(pickGroups(items, 3).others.map((p) => p.id), [1, 3])
  })
  it('いま開いている物が 40 件の外でも選んだ状態を出せる', () => {
    const items = Array.from({ length: 60 }, (_, i) => mk(i + 1))
    const g = pickGroups(items, 60)
    assert.ok(g.others.some((p) => p.id === 60))
    assert.equal(g.hidden, 60 - 41)
  })
  it('少ないときは全部出て隠れる物なし', () => {
    const g = pickGroups([mk(1), mk(2)], 1)
    assert.deepEqual(g.pinned, []); assert.deepEqual(g.recent, []); assert.equal(g.others.length, 2); assert.equal(g.hidden, 0)
  })
})
