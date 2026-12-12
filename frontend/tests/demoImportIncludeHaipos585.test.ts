// #585 デモの端末のガチャの取り込みで、確定枠（per_draw）の「配ポスの無料分も連数に入れる」が落ちる（本物の取り込み localImportBody は送り、サーバーは残す）
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha } from '../src/domain/types.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')
const { localImportBody } = await import('../src/api/http.ts')
beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

function ws() {
  const w = emptyWorkspace()
  const g: Gacha = {
    local_id: 'g1', name: '確定枠', draw_mode: 'repeatable', probability_mode: 'weight', pity_count: null,
    pity_rules: [{ type: 'per_draw', n: 3, quantity: 1, include_haipos: true, reward: { kind: 'tag_at_least', tag_local_id: 't-ssr' } }],
    pt: { pt_per_roll: 100, bundles: [], comp_pt: null, haipos_free_rolls: 1 },
    prizes: [
      { local_id: 'pS', name: 'SSR', tag_local_id: 't-ssr', weight: 0, is_lose: false, lose_message: null, stock_quantity: null },
      { local_id: 'pN', name: 'N', tag_local_id: 't-n', weight: 1, is_lose: false, lose_message: null, stock_quantity: null },
    ],
  }
  w.gachas.push(g)
  return w
}

test('本物の取り込みの本文には include_haipos が入る（比べるため）', () => {
  const body = localImportBody(ws()) as { gachas: { pity_rules: { include_haipos?: boolean }[] }[] }
  assert.equal(body.gachas[0].pity_rules[0].include_haipos, true)
})

test('デモの取り込みでも include_haipos が残り、2 連＋配ポス 1 回で確定枠が効く', async () => {
  const r = await api.importLocal(ws())
  const sid = r.gacha_set_ids.g1
  const t = await api.createTarget(r.project_id, '引く人')
  const out = await api.roll(r.project_id, sid, { target_id: t.id, count: 2, haipos: true })
  assert.deepEqual(out.items.filter((x) => x.prize_name === 'SSR').map((x) => x.count), [1], '有料 2 連＋配ポス 1 回 = 3 連で SSR が 1 個確定のはず')
  const s = await api.getSet(r.project_id, sid)
  assert.equal(s.pity_rules[0].include_haipos, true)
})
