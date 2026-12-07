// プランの価値に気づく場面の 1 行の案内（#380）: 条件の時だけ出る・閉じたら 30 日出ない・課金の無い設置では出ない。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { adsHint, cardHint, closeHint, discordHint, hintClosed, markPreview, ownPreview, storageHint } from '../src/domain/planHint.ts'
import { PLANS, PLAN_QUOTA_BYTES } from '../src/domain/plan.ts'

const GB = 1024 ** 3
const memory = () => { const m = new Map<string, string>(); return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v) } } }
const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')

test('容量: 80% 以上で次のプランを案内し、未満では出さない', () => {
  const free = { tier: 0 as const, quota_bytes: GB }
  assert.equal(storageHint(true, free, Math.ceil(GB * 0.8)), '300 円のプランで容量を 3GB に増やせます')
  assert.equal(storageHint(true, free, Math.floor(GB * 0.8)), null)
  assert.equal(storageHint(true, { tier: 300, quota_bytes: PLAN_QUOTA_BYTES[300] }, 3 * GB), '500 円のプランで容量を 5GB に増やせます')
})

test('容量: 500 円の人・無制限・広げた枠が上回る人・読み込み前・課金の無い設置は出さない', () => {
  assert.equal(storageHint(true, { tier: 500, quota_bytes: 5 * GB }, 5 * GB), null)
  assert.equal(storageHint(true, { tier: 0, quota_bytes: null }, 9 * GB), null)
  assert.equal(storageHint(true, { tier: 0, quota_bytes: 10 * GB }, 10 * GB), null)
  assert.equal(storageHint(true, { tier: 0, quota_bytes: 4 * GB }, 4 * GB), '500 円のプランで容量を 5GB に増やせます')
  assert.equal(storageHint(true, null, GB), null)
  assert.equal(storageHint(false, { tier: 0, quota_bytes: GB }, GB), null)
})

test('Discord: 無料の人だけ。課金の無い設置は出さない', () => {
  assert.equal(discordHint(true, { tier: 0 }), '300 円のプランで Discord 連携サーバーを 3 件に増やせます')
  assert.equal(discordHint(true, { tier: 300 }), null)
  assert.equal(discordHint(true, { tier: 500 }), null)
  assert.equal(discordHint(true, null), null)
  assert.equal(discordHint(false, { tier: 0 }), null)
})

test('カード: ロゴが入る無料・300 円の人だけ', () => {
  const d = { can_upload_design: false, watermark_show: true }
  assert.equal(cardHint(true, d), '500 円のプランでウォーターマークの変更と非表示ができます')
  assert.equal(cardHint(true, { can_upload_design: true, watermark_show: true }), null)
  assert.equal(cardHint(true, { watermark_show: true }), null) // 端末の値（プランが分からない）
  assert.equal(cardHint(true, null), null)
  assert.equal(cardHint(false, d), null)
})

test('広告: 配信元を設定した設置で、枠が出ているページを無料の人が開いた時だけ', () => {
  const free = { ads_hidden: false }
  assert.equal(adsHint(true, true, free, true), '300 円のプランで受け取りページの広告を非表示にできます')
  assert.equal(adsHint(true, false, free, true), null)
  assert.equal(adsHint(true, true, free, false), null)
  assert.equal(adsHint(true, true, { ads_hidden: true }, true), null)
  assert.equal(adsHint(true, true, null, true), null)
  assert.equal(adsHint(false, true, free, true), null)
})

test('閉じた種類は 30 日出さない。ほかの種類は出る', () => {
  const s = memory()
  const day = 24 * 60 * 60 * 1000
  assert.equal(hintClosed('storage', s, 0), false)
  closeHint('storage', s, 1000)
  assert.equal(hintClosed('storage', s, 1000 + 30 * day - 1), true)
  assert.equal(hintClosed('storage', s, 1000 + 30 * day), false)
  assert.equal(hintClosed('discord', s, 1000), false)
})

test('プレビューの印: 開いた本人の、開いた受け取りページだけ。参加者・未ログイン・別のアカウントには出さない', () => {
  const s = memory()
  assert.equal(ownPreview(1, '/dl/abc', s), false) // 印の無い端末（参加者）
  markPreview('https://example.com/dl/abc', 1, s)
  assert.equal(ownPreview(1, '/dl/abc', s), true)
  assert.equal(ownPreview(1, '/dl/other', s), false)
  assert.equal(ownPreview(2, '/dl/abc', s), false)
  assert.equal(ownPreview(undefined, '/dl/abc', s), false)
  markPreview('/dl/all/xyz', 1, s)
  assert.equal(ownPreview(1, '/dl/all/xyz', s), true)
  markPreview(null, 1, s)
  markPreview('/dl/zzz', undefined, s)
  assert.equal(ownPreview(1, '/dl/all/xyz', s), true)
})

test('案内の数字は /plan の比較表と同じ', () => {
  const items = (t: number) => PLANS.find((p) => p.tier === t)!.items
  assert.ok(items(300).includes('容量 3GB') && items(300).includes('Discord 連携サーバー 3 件') && items(300).includes('受け取りページの広告非表示'))
  assert.ok(items(500).includes('容量 5GB') && items(500).includes('ウォーターマークの変更と非表示'))
})

test('部品は 1 行の文・/plan へのリンク・閉じるボタン。モーダルにしない', () => {
  const c = read('components/PlanHint.vue')
  assert.match(c, /to="\/plan">プランを見る</)
  assert.match(c, /aria-label="案内を閉じる" @click="close"/)
  assert.match(c, /v-if="text && !closed"/)
  assert.match(c, /ref\(hintClosed\(props\.kind, localStorage\)\)/)
  assert.match(c, /closeHint\(props\.kind, localStorage\); closed\.value = true/)
  assert.doesNotMatch(c, /<dialog|role="dialog"|aria-modal/)
})

test('4 か所に置き、受け取りページのプレビューを開く操作に印を付ける', () => {
  assert.match(read('components/account/FilesTab.vue'), /kind="storage" :text="storageHint\(features\.billing, plan, used\)"/)
  assert.match(read('views/account/DiscordSettings.vue'), /e\.status === 402\) full\.value = \{ id, text: discordHint\(features\.value\.billing,/)
  assert.match(read('components/account/CardSettings.vue'), /kind="card" :text="cardHint\(features\.billing, d\)"/)
  for (const f of ['views/Receive.vue', 'views/ReceiveAll.vue']) assert.match(read(f), /kind="ads" :text="hint"/)
  assert.match(read('composables/adsHint.ts'), /features\.value\.billing && ownPreview\(user\.value\?\.id, path\(\), localStorage\)/)
  for (const f of ['views/account/SetRun.vue', 'views/account/TargetDetail.vue', 'views/people/PersonDetail.vue']) assert.match(read(f), /@click="openPreview\(/)
  assert.match(read('views/GachaRun.vue'), /openOwn = \(\) => openPreview\(dlUrl\)/)
  assert.match(read('views/GachaRun.vue'), /@click="openOwn"/)
})
