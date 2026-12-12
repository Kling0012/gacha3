// #542: 端末のガチャの「複製」が景品の local_id を元のガチャと同じままにし、取り込みで景品の参照がガチャをまたいで重なる
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { localImportBody } from '../src/api/http.ts'
import { roll, toDraw } from '../src/domain/draw.ts'
import { copyGacha, emptyWorkspace, fromTemplate } from '../src/domain/templates.ts'
import type { Gacha, Workspace } from '../src/domain/types.ts'

function base(): { ws: Workspace; g: Gacha } {
  const ws = emptyWorkspace()
  const g = fromTemplate('yami')
  g.pity_rules = [{ type: 'total_count', n: 10, quantity: 1, reward: { kind: 'prize', prize_local_id: g.prizes[0].local_id } }]
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'あお' })
  ws.draws.unshift(toDraw(roll(ws, g, 'l1', { mode: 'count', count: 30 }), g.local_id, 'l1', 'd1'))
  return { ws, g }
}

test('複製は景品ごとに新しい local_id を振り、天井の「景品を指定」も複製の中の景品を指す', () => {
  const { g } = base()
  const c = copyGacha(g, `${g.name} のコピー`)
  assert.notEqual(c.local_id, g.local_id)
  assert.equal(c.name, '闇ガチャ のコピー')
  const orig = new Set(g.prizes.map((p) => p.local_id))
  assert.equal(c.prizes.length, g.prizes.length)
  for (const p of c.prizes) assert.equal(orig.has(p.local_id), false)
  assert.deepEqual(c.prizes.map((p) => p.name), g.prizes.map((p) => p.name))
  const r = c.pity_rules[0].reward
  assert.equal(r.kind, 'prize')
  assert.equal(r.kind === 'prize' && r.prize_local_id, c.prizes[0].local_id)
  // 元のガチャは変えない
  assert.equal(g.pity_rules[0].reward.kind === 'prize' && g.pity_rules[0].reward.prize_local_id, g.prizes[0].local_id)
})

test('GachaEdit の duplicate は copyGacha を使う', () => {
  const src = readFileSync(new URL('../src/views/GachaEdit.vue', import.meta.url), 'utf8')
  const body = src.slice(src.indexOf('function duplicate()'), src.indexOf('function del()'))
  assert.match(body, /copyGacha\(/)
  assert.doesNotMatch(body, /JSON\.parse/)
})

test('今までの複製（景品の local_id が同じ）を含む端末でも、取り込みの景品の local_id はガチャをまたいで重ならず、記録・累計・天井は自分のガチャの景品を指す', () => {
  const { ws, g } = base()
  const c = JSON.parse(JSON.stringify(g)) as Gacha // 直す前の duplicate と同じ写し方
  c.local_id = 'gcopy'; c.name = `${g.name} のコピー`
  ws.gachas.push(c)
  ws.draws.unshift(toDraw(roll(ws, c, 'l1', { mode: 'count', count: 5 }), c.local_id, 'l1', 'd2'))
  ws.tallies = { [c.local_id]: { l1: { rolls: 3, paid: 3, pt: 30, haipos: 0, prizes: { [c.prizes[1].local_id]: 3 } } } }
  const before = JSON.stringify(ws)
  const body = localImportBody(ws)
  const all = body.gachas.flatMap((x) => x.prizes.map((p) => p.local_id))
  assert.equal(new Set(all).size, all.length)
  const names = new Map(body.gachas.map((x) => [x.local_id, new Map(x.prizes.map((p) => [p.local_id, p.name]))]))
  const nameOf = (gid: string, pid: string) => names.get(gid)!.get(pid)
  // 元のガチャは今まで通りの id。記録の景品は同じ名前の自分のガチャの景品
  assert.deepEqual(body.gachas[0].prizes.map((p) => p.local_id), g.prizes.map((p) => p.local_id))
  for (const d of body.draws) {
    const src = ws.draws.find((x) => x.local_id === d.local_id)!
    const gg = ws.gachas.find((x) => x.local_id === d.gacha_local_id)!
    d.results.forEach((r, i) => assert.equal(nameOf(d.gacha_local_id, r.prize_local_id!), gg.prizes.find((p) => p.local_id === src.results[i].prize_local_id)!.name))
  }
  for (const x of body.gachas) for (const r of x.pity_rules) for (const pid of (r.prize_local_ids as string[] | undefined) ?? []) assert.equal(nameOf(x.local_id, pid), g.prizes[0].name)
  const tally = body.tallies!.gcopy!.l1!
  assert.deepEqual(Object.keys(tally.prizes).map((pid) => nameOf('gcopy', pid)), [g.prizes[1].name])
  assert.equal(Object.values(tally.prizes)[0], 3)
  // 端末の保存は変えない
  assert.equal(JSON.stringify(ws), before)
})
