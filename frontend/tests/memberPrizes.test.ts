// メンバーごとのファイル（#383）とメンバー分の保存（#387）を、デモの偽サーバーでもサーバーと同じ動きにする。
// 見本: ガチャ 50 の景品 63 はファイル 33。メンバー 70（受け取り demo）も 71 も当てている。ファイル 37・40 は 71 が持っていない
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

// 保存を消すと次の呼び出しで見本から作り直す
beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

const pageOf = async (tid: number) => api.dlPage((await api.listTargets(10)).find((x) => x.id === tid)!.dl_token)
const idsOf = (p: { files: { id: number }[]; text_entries: { id: number }[] }) => [...p.files, ...p.text_entries].map((f) => f.id)
const zipNames = async (tid: number, range?: { gacha_set_id?: number; draw?: string }) =>
  (await (await api.memberZip(10, tid, range)).blob.text()).split('\n').filter(Boolean).slice(1).sort()
const status = (n: number) => (e: unknown) => (e as { status?: number }).status === n

test('割当のあるメンバーは景品のファイルの代わりに割当のファイルを受け取る', async () => {
  await api.setPrizeOverride(10, 50, 63, 70, 40)
  const ids = idsOf(await api.dlPage('demo'))
  assert.ok(ids.includes(40))
  assert.ok(!ids.includes(33))
})

test('割当の無いメンバーは景品のファイルのまま', async () => {
  await api.setPrizeOverride(10, 50, 63, 70, 40)
  const ids = idsOf(await pageOf(71))
  assert.ok(ids.includes(33))
  assert.ok(!ids.includes(40))
})

test('ファイル未設定の景品でも割当のあるメンバーは受け取れる', async () => {
  const s = await api.createSet(10, { name: '準備中だけ' })
  const p = await api.addPrize(10, s.id, { name: '後から渡す', weight: 1, file_id: null })
  await api.roll(10, s.id, { target_id: 71, count: 1 })
  const mine = async () => (await pageOf(71)).files.filter((f) => f.gacha_set_id === s.id).map((f) => f.id)
  assert.deepEqual(await mine(), [])
  await api.setPrizeOverride(10, s.id, p.id, 71, 37)
  assert.deepEqual(await mine(), [37])
})

test('割当を削除すると景品のファイルに戻る', async () => {
  const row = await api.setPrizeOverride(10, 50, 63, 70, 40)
  assert.ok(!idsOf(await api.dlPage('demo')).includes(33))
  await api.removePrizeOverride(10, 50, 63, row.id)
  const ids = idsOf(await api.dlPage('demo'))
  assert.ok(ids.includes(33))
  assert.ok(!ids.includes(40))
})

test('ハズレの景品には割当を設定できない', async () => {
  await assert.rejects(api.setPrizeOverride(10, 50, 66, 70, 40), status(400))
})

test('メンバー分の保存: 範囲なしは当たった物と個別の景品の全部。テキストは入らない', async () => {
  const all = await zipNames(70)
  assert.equal(all.length, 8)
  assert.ok(all.includes('お礼の動画.mp4')) // 個別の景品
  assert.ok(!all.some((n) => n.startsWith('高画質版'))) // テキストの景品
})

test('メンバー分の保存: ガチャ別はそのガチャで当たった物だけ', async () => {
  assert.deepEqual(await zipNames(70, { gacha_set_id: 51 }), ['おやすみボイス.mp3'])
})

test('メンバー分の保存: 引き別は履歴の行の key の 1 回分だけ', async () => {
  const row = (await api.historyDraws(10, { target_id: 70, gacha_set_id: 50 })).items[0] // 新しい方の引き
  assert.deepEqual(await zipNames(70, { draw: row.key }), ['ボイス「ただいま」.mp3', 'ロック画面.png', '壁紙 A.jpg', '壁紙 B.jpg', 'スタンプ.png'].sort())
  assert.deepEqual(await zipNames(70, { draw: 'd80' }), ['アイコン.png', 'ロック画面.png', '壁紙 A.jpg', '壁紙 B.jpg', 'スタンプ.png'].sort())
})

test('メンバー分の保存にも割当を反映する', async () => {
  await api.setPrizeOverride(10, 51, 68, 70, 37)
  assert.deepEqual(await zipNames(70, { gacha_set_id: 51 }), ['お礼の動画.mp4'])
})

test('メンバー分の保存: 保存できるファイルが無い範囲は 404 で断る', async () => {
  await assert.rejects(api.memberZip(10, 72, { draw: 'd84' }), status(404)) // テキストの景品だけの引き
})

test('メンバー分の保存: ほかのメンバーの引きは出さない', async () => {
  await assert.rejects(api.memberZip(10, 71, { draw: 'd80' }), status(404))
})
