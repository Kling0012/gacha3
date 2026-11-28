<script setup lang="ts">
// プランのページ（2026-11-24 設計案 v13）: プラン一覧・メールアドレスの確認・招待コード・チケット。
// BILLING_ENABLED の設置だけ（メニューから出る）。申し込み・変更・お支払いの管理は Stripe の鍵がある設置だけ（features.checkout）。
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import { ApiError } from '../../api/index.ts'
import { paid, type BillingSub, type InviteCode, type MyPlan, type Ticket } from '../../api/paid.ts'
import { INVITE_RESULT, PLANS, bytesLabel, grantedFromQuery, inviteFull, looksLikeCode, signupInviteToast, ticketUsedMessage } from '../../domain/plan.ts'
import { features } from '../../store/features.ts'
import { copyText, toast } from '../../toast.ts'

const route = useRoute()
const router = useRouter()
const plan = ref<MyPlan | null>(null)
const invite = ref<InviteCode | null>(null)
const tickets = ref<Ticket[]>([])
const days = ref(14)
const loadErr = ref('')

const code = ref(typeof route.query.invite === 'string' ? route.query.invite : '')
const codeMsg = ref('')
const verifyCode = ref('')
const verifyMsg = ref('')
const sent = ref(false)
const justGranted = ref<number | null>(null)
const busy = ref(false)

const sub = ref<BillingSub | null>(null)
const confirmTier = ref<300 | 500 | null>(null)
const dlg = ref<HTMLDialogElement>()
const subTier = computed(() => (sub.value && sub.value.status ? sub.value.tier : 0))
const nextBill = computed(() => sub.value?.current_period_end ? new Date(sub.value.current_period_end).toLocaleDateString('ja-JP') : '')
function actionLabel(_t: number) { return subTier.value ? 'プランを変更' : '申し込む' }
function ask(t: 300 | 500) { confirmTier.value = t; dlg.value?.showModal() }
async function go() {
  const t = confirmTier.value
  if (!t) return
  try {
    const r = await run(() => paid.checkout(t))
    if (r?.url) { location.href = r.url; return }
    if (r?.changed) { dlg.value?.close(); toast(t > subTier.value ? 'プランを変更しました' : '次回の請求日からプランを変更します'); await load() }
  } catch (e) { toast(e instanceof ApiError ? e.message : 'お申し込みを開始できませんでした') }
}
async function manage() {
  try { const r = await run(() => paid.portal()); if (r) location.href = r.url } catch (e) { toast(e instanceof ApiError ? e.message : '開けませんでした') }
}
const unused = computed(() => tickets.value.filter((t) => !t.used_at))
const full = computed(() => inviteFull(invite.value))
const until = computed(() => plan.value?.ends_at ? new Date(plan.value.ends_at).toLocaleDateString('ja-JP') : '')

async function load() {
  loadErr.value = ''
  try {
    const [p, i, t] = await Promise.all([paid.plan(), paid.inviteCode(), paid.tickets()])
    plan.value = p; invite.value = i; tickets.value = t.tickets; days.value = t.days
    if (features.value.checkout) sub.value = await paid.subscription()
  } catch (e) { loadErr.value = e instanceof ApiError ? e.message : '読み込めませんでした' }
}
onMounted(async () => {
  if (route.query.checkout === 'done') toast('お申し込みを受け付けました。反映まで少しかかる場合があります')
  await load()
  // 外部ログインの作成でその場で付いたチケット: 「今すぐ使用」を 1 回だけ出す（再読み込みでは出さない）
  const g = grantedFromQuery(route.query.granted)
  if (g != null) {
    if (unused.value.some((t) => t.id === g)) justGranted.value = g
    const { granted: _g, ...rest } = route.query
    router.replace({ query: rest })
  }
})

async function run<T>(fn: () => Promise<T>): Promise<T | undefined> {
  busy.value = true
  try { return await fn() } finally { busy.value = false }
}

async function copy(kind: 'code' | 'link') {
  if (!invite.value) return
  if (await copyText(kind === 'code' ? invite.value.code : invite.value.link)) toast(kind === 'code' ? '招待コードをコピーしました' : '招待リンクをコピーしました')
}
async function regenerate() {
  if (!confirm('招待コードを再発行しますか。今のコードは使用できなくなります')) return
  const r = await run(() => paid.regenerateCode())
  if (r) { invite.value = r; toast('招待コードを再発行しました') }
}
async function apply() {
  codeMsg.value = ''
  if (!looksLikeCode(code.value)) { codeMsg.value = INVITE_RESULT.not_found; return }
  try {
    const r = await run(() => paid.applyCode(code.value))
    if (!r) return
    codeMsg.value = r.status === 'ok' ? signupInviteToast('ok', r.email_verified)!.text : INVITE_RESULT[r.status] ?? '登録できませんでした'
    if (r.status === 'ok') {
      if (r.granted.length) justGranted.value = r.granted[0]
      await load()
    }
  } catch (e) { codeMsg.value = e instanceof ApiError ? e.message : '登録できませんでした' }
}
async function send() {
  verifyMsg.value = ''
  try {
    const r = await run(() => paid.sendVerify())
    if (r?.verified) { await load(); return }
    sent.value = true
    toast('確認コードを送信しました')
  } catch (e) { verifyMsg.value = e instanceof ApiError ? e.message : '送信できませんでした' }
}
async function verify() {
  verifyMsg.value = ''
  try {
    const r = await run(() => paid.verify(verifyCode.value))
    if (!r) return
    toast('メールアドレスを確認しました')
    if (r.granted.length) justGranted.value = r.granted[0]
    await load()
  } catch (e) { verifyMsg.value = e instanceof ApiError ? e.message : '確認できませんでした' }
}
async function use(id?: number) {
  try {
    const r = await run(() => paid.useTicket(id))
    if (r?.used) { justGranted.value = null; toast(ticketUsedMessage(r, days.value)); await load() }
  } catch (e) { toast(e instanceof ApiError ? e.message : '使用できませんでした') }
}
</script>

<template>
  <main id="main" class="page wide" tabindex="-1">
    <header class="bar"><h1>プラン</h1></header>
    <p v-if="loadErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ loadErr }}</p>

    <div v-if="justGranted" class="granted" role="status">
      <p class="grow">招待特典のチケットを受け取り済み</p>
      <button class="btn primary" type="button" :disabled="busy" @click="use(justGranted)">今すぐ使用</button>
      <button class="btn" type="button" @click="justGranted = null">あとで</button>
    </div>

    <section class="plans" aria-label="プラン一覧">
      <article v-for="p in PLANS" :key="p.tier" class="plan" :class="{ now: plan?.tier === p.tier }" :aria-current="plan?.tier === p.tier ? 'true' : undefined">
        <header class="plan-head">
          <h2>{{ p.name }}</h2>
          <span v-if="plan?.tier === p.tier" class="badge accent">現在のプラン</span>
        </header>
        <p class="price num">{{ p.price }}</p>
        <ul class="items">
          <li v-for="it in p.items" :key="it"><Icon name="check" size="sm" />{{ it }}</li>
        </ul>
        <div class="plan-foot">
          <p v-if="plan?.tier === p.tier && p.tier && until" class="small muted">{{ until }} まで</p>
          <p v-if="plan?.tier === p.tier" class="small muted num">利用中 容量 {{ bytesLabel(plan.quota_bytes) }}<template v-if="plan.discord_slots != null"> · Discord {{ plan.discord_slots }} 件</template></p>
          <p v-if="sub?.pending_tier === p.tier" class="small"><span class="badge">次回の請求日から</span></p>
          <button v-if="features.checkout && p.tier && p.tier !== subTier && sub?.pending_tier !== p.tier" class="btn" :class="{ primary: !subTier }" type="button" :disabled="busy" @click="ask(p.tier as 300 | 500)">{{ actionLabel(p.tier) }}</button>
        </div>
      </article>
    </section>
    <div v-if="features.checkout && sub?.status" class="row wrap manage">
      <p class="small muted grow">{{ sub.cancel_at_period_end ? `${nextBill} に解約` : `次回の請求日 ${nextBill}` }}</p>
      <button class="btn" type="button" :disabled="busy" @click="manage">お支払いの管理</button>
    </div>

    <div class="cols">
      <section class="panel" aria-labelledby="h-invite">
        <h2 id="h-invite">招待コード</h2>
        <template v-if="invite">
          <p class="code num" aria-label="あなたの招待コード">{{ invite.code }}</p>
          <div class="row wrap">
            <button class="btn primary" type="button" :disabled="full" @click="copy('code')"><Icon name="copy" size="sm" />コードをコピー</button>
            <button class="btn" type="button" :disabled="full" @click="copy('link')"><Icon name="link" size="sm" />リンクをコピー</button>
            <button class="btn quiet" type="button" :disabled="busy" @click="regenerate">再発行</button>
          </div>
          <p class="small num" :class="{ muted: !full }">使用 {{ invite.used }} / {{ invite.max_uses }} 人<template v-if="full">・上限に達しました</template></p>

          <h3 class="sub-h">招待コードの登録</h3>
          <p v-if="invite.received" class="small"><Icon name="check" size="sm" />登録済み</p>
          <form v-else class="row wrap" @submit.prevent="apply">
            <label class="field grow">招待コード
              <input v-model="code" name="invite" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="12" placeholder="K7PM-Q4XA" />
            </label>
            <button class="btn" type="submit" :disabled="busy || !code">登録</button>
          </form>
          <p v-if="codeMsg" class="small" role="status">{{ codeMsg }}</p>
        </template>
      </section>

      <section class="panel" aria-labelledby="h-ticket">
        <h2 id="h-ticket">チケット</h2>
        <p class="num"><strong class="big-n">{{ unused.length }}</strong> 枚</p>
        <button class="btn primary" type="button" :disabled="busy || !unused.length" @click="use()">チケットを使用</button>
        <p class="small muted">{{ subTier === 500 ? `1 枚で次回の請求日を ${days} 日後に変更` : `1 枚で 500 円プランを ${days} 日間` }}</p>

        <template v-if="invite && !invite.email_verified">
          <h3 class="sub-h">メールアドレスの確認</h3>
          <p class="small muted">確認後に招待特典を受け取り</p>
          <button v-if="!sent" class="btn" type="button" :disabled="busy" @click="send"><Icon name="mail" size="sm" />確認コードを送信</button>
          <form v-else class="row wrap" @submit.prevent="verify">
            <label class="field grow">確認コード
              <input v-model="verifyCode" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" />
            </label>
            <button class="btn primary" type="submit" :disabled="busy || verifyCode.length < 6">確認</button>
          </form>
          <p v-if="verifyMsg" class="err" role="alert"><Icon name="alert" size="sm" />{{ verifyMsg }}</p>
        </template>
      </section>
    </div>
    <p v-if="!features.billing" class="small muted">有料プランは利用不可</p>
    <dialog ref="dlg" class="confirm" aria-labelledby="cf-h" @close="confirmTier = null">
      <form v-if="confirmTier" method="dialog" class="stack" @submit.prevent="go">
        <h2 id="cf-h">お申し込みの確認</h2>
        <dl class="cf">
          <dt>プラン</dt><dd>{{ confirmTier }} 円プラン</dd>
          <dt>料金</dt><dd>月額 {{ confirmTier }} 円</dd>
          <dt>更新</dt><dd>毎月自動更新</dd>
          <dt>解約</dt><dd>お支払いの管理からいつでも解約可能。解約後も期間の終わりまで利用可能</dd>
          <template v-if="subTier && confirmTier > subTier"><dt>変更</dt><dd>即時に切り替え。差額は日割りで請求</dd></template>
          <template v-else-if="subTier"><dt>変更</dt><dd>{{ nextBill }} の請求日から切り替え</dd></template>
        </dl>
        <div class="row end">
          <button class="btn" type="button" @click="dlg?.close()">取り消し</button>
          <button class="btn primary" type="submit" :disabled="busy">{{ subTier ? '変更を確定' : 'お支払いへ進む' }}</button>
        </div>
      </form>
    </dialog>
  </main>
</template>

<style scoped>
.plans { display: grid; gap: var(--space-3); grid-template-columns: 1fr; }
@media (min-width: 720px) { .plans { grid-template-columns: repeat(3, 1fr); } }
.plan { display: flex; flex-direction: column; gap: var(--space-2); padding: var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
/* 並んだカードで主ボタンの高さをそろえる: 機能の行数が違っても下端に置く */
.plan-foot { display: grid; gap: var(--space-2); margin-top: auto; }
.plan-foot:empty { display: none; }
.plan.now { border-color: var(--color-primary); box-shadow: inset 0 0 0 1px var(--color-primary); }
.plan-head { display: flex; align-items: center; gap: var(--space-2); justify-content: space-between; }
.plan-head h2 { font-size: var(--text-md); }
.price { font-size: var(--text-xl); font-weight: 700; }
.items { display: grid; gap: var(--space-1); padding: 0; margin: 0; list-style: none; font-size: var(--text-sm); }
.items li { display: flex; gap: var(--space-2); align-items: center; }
.cols { display: grid; gap: var(--space-3); margin-top: var(--space-4); }
@media (min-width: 720px) { .cols { grid-template-columns: 1fr 1fr; } }
.panel { display: grid; align-content: start; gap: var(--space-3); padding: var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
.panel h2 { font-size: var(--text-md); }
.sub-h { font-size: var(--text-sm); margin-top: var(--space-2); }
.code { font-size: var(--text-xl); font-weight: 700; letter-spacing: 0.08em; }
.big-n { font-size: var(--text-xl); }
.wrap { flex-wrap: wrap; align-items: end; }
.manage { margin-top: var(--space-3); align-items: center; }
.confirm { width: min(520px, calc(100vw - 32px)); padding: var(--space-6); border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-card); color: var(--color-foreground); }
.confirm::backdrop { background: rgb(0 0 0 / 0.4); }
.cf { display: grid; grid-template-columns: auto 1fr; gap: var(--space-2) var(--space-4); margin: 0; font-size: var(--text-sm); }
.cf dt { font-weight: 700; }
.cf dd { margin: 0; }
.end { justify-content: flex-end; }
.granted { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); margin-bottom: var(--space-4); padding: var(--space-3) var(--space-4); background: var(--color-card); border: 1px solid var(--color-primary); border-radius: var(--radius-lg); }
.granted .grow { flex: 1; min-width: 12em; font-weight: 700; }
</style>
