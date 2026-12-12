// #587 デモで引切のガチャに残りより多く頼んだ時の断り方がサーバーと違う。
// サーバー（gacha_engine.roll_gacha）: 「残り全部確定」（pity_count）がこの回で発動する時だけ、残りより多く頼んでも引ける分だけ引く。それ以外は 400。
// デモ（mock.ts doRoll）: 結果に天井の行が 1 つでもあるかで決めている。
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')
beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

test('毎回の天井（every_n）だけのガチャで残り 2 回に 3 連を頼むと、サーバーと同じく 400 で断る', async () => {
  const s = await api.createSet(10, { name: '引切', draw_mode: 'exhaustible_target' })
  await api.addPrize(10, s.id, { name: 'A', weight: 1 })
  await api.addPrize(10, s.id, { name: 'B', weight: 1 })
  const sp = await api.addPrize(10, s.id, { name: 'S', weight: 0 })
  await api.updateSet(10, s.id, { pity_rules: [{ type: 'every_n', n: 1, quantity: 1, reward: { kind: 'prize', prize_id: sp.id } }] })
  const t = await api.createTarget(10, '引く人')
  // サーバー: pity_count が無いので pity_triggered は false、total_count 3 > 出せる景品 2 → 400「…残り抽選可能回数は 2 回です」
  await assert.rejects(api.roll(10, s.id, { target_id: t.id, count: 3 }), (e: { status: number }) => e.status === 400)
})

test('「残り全部確定」がこの回で発動する時は、渡す物が残っていなくても引ける分だけ引く（サーバーは 400 にしない）', async () => {
  const s = await api.createSet(10, { name: '引切 2', draw_mode: 'exhaustible_target' })
  await api.addPrize(10, s.id, { name: 'A', weight: 1 })
  await api.addPrize(10, s.id, { name: 'B', weight: 1 })
  await api.updateSet(10, s.id, { pity_enabled: true, pity_count: 2 })
  const t = await api.createTarget(10, '引く人')
  // サーバー: paid_planned = min(3, 2) = 2 で pity_count 2 をまたぐので pity_triggered → 断らずに 2 連
  const r = await api.roll(10, s.id, { target_id: t.id, count: 3 })
  assert.equal(r.paid_rolls, 2)
})
