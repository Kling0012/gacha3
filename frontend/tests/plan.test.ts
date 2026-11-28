import { test } from 'node:test'
import assert from 'node:assert/strict'
import { INVITE_RESULT, PLANS, bytesLabel, looksLikeCode, normalizeCode } from '../src/domain/plan.ts'

test('招待コードは大小・ハイフン・空白を区別しない', () => {
  assert.equal(normalizeCode(' k7pm-q4xa '), 'K7PMQ4XA')
  assert.equal(looksLikeCode('k7pm q4xa'), true)
  assert.equal(looksLikeCode('K7PM-Q4X0'), false) // 0 は使わない
  assert.equal(looksLikeCode('K7PM'), false)
})

test('プランは 3 つ、結果の文言は 6 種', () => {
  assert.deepEqual(PLANS.map((p) => p.tier), [0, 300, 500])
  assert.equal(Object.keys(INVITE_RESULT).length, 6)
  assert.ok(!Object.values(INVITE_RESULT).some((s) => /今月の上限/.test(s)))
})

test('容量の表示', () => {
  assert.equal(bytesLabel(null), '無制限')
  assert.equal(bytesLabel(100 * 1024 ** 2), '100MB')
  assert.equal(bytesLabel(100 * 1024 ** 2 + 1024 ** 3), '1.1GB')
})

// 2026-11-28 利用者「無料プランのストレージを 1GB、300 で 3GB、500 で 5GB」: 合計の容量で表示し、backend の設定と同じにする
test('プランの容量は合計で 1GB・3GB・5GB、config.py と同じ', async () => {
  const { readFileSync } = await import('node:fs')
  const { PLAN_QUOTA_BYTES } = await import('../src/domain/plan.ts')
  const cfg = readFileSync(new URL('../../backend/app/config.py', import.meta.url), 'utf8')
  const bytes = (name: string) => {
    const m = cfg.match(new RegExp(`${name}: int = ([\\d\\s*]+)`))
    assert.ok(m, `${name} が config.py に無い`)
    return m[1].split('*').reduce((a, b) => a * Number(b.trim()), 1)
  }
  assert.equal(PLAN_QUOTA_BYTES[0], bytes('DEFAULT_STORAGE_QUOTA_BYTES'))
  assert.equal(PLAN_QUOTA_BYTES[300], bytes('PLAN_QUOTA_BYTES_300'))
  assert.equal(PLAN_QUOTA_BYTES[500], bytes('PLAN_QUOTA_BYTES_500'))
  const quota = PLANS.map((p) => p.items.find((t) => t.startsWith('容量')))
  assert.deepEqual(quota, ['容量 1GB', '容量 3GB', '容量 5GB'])
  assert.ok(!PLANS.some((p) => p.items.some((t) => /追加$/.test(t) && t.startsWith('容量'))))
})

// 2026-11-28 利用者「合わせて」: 招待とチケットを 11-24 16:27〜16:41 の決定に合わせる
test('招待の数字は config.py と同じ: 1 コード 20 人・チケット 14 日', async () => {
  const { readFileSync } = await import('node:fs')
  const { INVITE_MAX_USES, TICKET_DAYS } = await import('../src/domain/plan.ts')
  const cfg = readFileSync(new URL('../../backend/app/config.py', import.meta.url), 'utf8')
  assert.equal(INVITE_MAX_USES, Number(cfg.match(/INVITE_CODE_MAX_USES: int = (\d+)/)![1]))
  assert.equal(TICKET_DAYS, Number(cfg.match(/INVITE_TICKET_DAYS: int = (\d+)/)![1]))
  assert.equal(INVITE_MAX_USES, 20)
  assert.equal(TICKET_DAYS, 14)
})

test('作成直後の 1 行: 招待コードを入れなかった人には特典の話を出さない', async () => {
  const { signupInviteToast } = await import('../src/domain/plan.ts')
  assert.equal(signupInviteToast(null, false), null)
  assert.deepEqual(signupInviteToast('ok', false), { text: '招待コードを登録しました。メールアドレスの確認後にチケットを付与します', action: '確認する' })
  assert.equal(signupInviteToast('ok', true)!.action, null)
  assert.match(signupInviteToast('full', false)!.text, /人数の上限に達しました。プランのページから再度入力できます/)
})

test('チケットを使用した後の 1 行は、500 円プランのお申し込み中なら請求日の変更', async () => {
  const { ticketUsedMessage } = await import('../src/domain/plan.ts')
  assert.equal(ticketUsedMessage({ mode: 'extend_subscription' }, 14), '次回の請求日を 14 日後に変更しました')
  assert.match(ticketUsedMessage({ mode: 'entitlement', ends_at: '2026-12-12T00:00:00Z' }, 14), /^500 円プランを .+ まで有効にしました$/)
})

test('20 人に達した招待コードはコピーを止める・付与の直後の「今すぐ使用」', async () => {
  const { inviteFull, grantedFromQuery } = await import('../src/domain/plan.ts')
  assert.equal(inviteFull({ used: 19, max_uses: 20 }), false)
  assert.equal(inviteFull({ used: 20, max_uses: 20 }), true)
  assert.equal(inviteFull(null), false)
  assert.equal(grantedFromQuery('12'), 12)
  for (const bad of [undefined, '', '0', '-1', '1e3', 'abc', ['1']]) assert.equal(grantedFromQuery(bad), null)
})

test('作成ページ: ログイン済みで招待リンクを開いたらプランへ、作成後の特典の 1 行は招待コードを入れた時だけ', async () => {
  const { readFileSync } = await import('node:fs')
  const src = readFileSync(new URL('../src/views/Auth.vue', import.meta.url), 'utf8')
  assert.match(src, /path: '\/plan', query: \{ invite:/)
  assert.doesNotMatch(src, /メールアドレスを確認すると招待特典を受け取れます/)
  const plan = readFileSync(new URL('../src/views/account/Plan.vue', import.meta.url), 'utf8')
  assert.match(plan, /grantedFromQuery\(route\.query\.granted\)/)
  // 招待コードは「招待とチケット」のページ（/settings/invite）。/plan?invite= は router.ts でそこへ
  const inv = readFileSync(new URL('../src/views/account/Invite.vue', import.meta.url), 'utf8')
  assert.match(inv, /:disabled="full" @click="copy\('code'\)"/)
  assert.match(inv, /route\.query\.invite/)
  const router = readFileSync(new URL('../src/router.ts', import.meta.url), 'utf8')
  assert.match(router, /path: '\/plan'[^\n]*\n[^\n]*to\.query\.invite === 'string' \? \{ path: '\/settings\/invite', query: to\.query \}/)
  const tk = readFileSync(new URL('../src/components/account/tickets.ts', import.meta.url), 'utf8')
  assert.match(tk, /toast\(ticketUsedMessage\(r, days\.value\)\)/)
  for (const f of [plan, inv, tk]) assert.doesNotMatch(f, /日間追加しました/)
  const email = readFileSync(new URL('../src/views/auth/SignupEmail.vue', import.meta.url), 'utf8')
  assert.match(email, /router\.replace\(r\.next \|\| '\/p'\)/)
})
