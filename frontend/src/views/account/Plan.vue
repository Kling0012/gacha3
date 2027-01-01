<script setup lang="ts">
// プランのページ（docs/design/mock の viewPlan）: チケット・現在のプラン・プラン一覧。
// BILLING_ENABLED の設置だけ（メニューから出る）。申し込み・変更・お支払いの管理は Stripe の鍵がある設置だけ（features.checkout）。
// 招待コード・メールアドレスの確認は「招待とチケット」（Invite.vue）。チケットの使用はここにも置く（案内の「プラン」の「チケットを使用」）
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import LiveStatus from '../../components/LiveStatus.vue'
import SettingsTabs from '../../components/SettingsTabs.vue'
import { useTickets } from '../../components/account/tickets.ts'
import { ApiError, api } from '../../api/index.ts'
import { paid, type BillingSub, type MyPlan } from '../../api/paid.ts'
import { PLANS, bytesLabel, grantedFromQuery } from '../../domain/plan.ts'
import { planViewToday } from '../../domain/siteUsage.ts'
import { features, featuresLoaded } from '../../store/features.ts'
import { toast } from '../../toast.ts'

const route = useRoute()
const router = useRouter()
const plan = ref<MyPlan | null>(null)
const loadErr = ref('')
const { invite, days, justGranted, busy, unused, loadTickets, run, use } = useTickets(load)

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
const current = computed(() => PLANS.find((p) => p.tier === plan.value?.tier) ?? null)
// 招待の用事が残っている人には「招待とチケット」への入口を出す（アカウント作成の 1 行の「入力する」「確認する」から来る所）
const pending = computed(() => !!invite.value && (!invite.value.received || !invite.value.email_verified))
const until = computed(() => plan.value?.ends_at ? new Date(plan.value.ends_at).toLocaleDateString('ja-JP') : '')

async function load() {
  loadErr.value = ''
  try {
    await featuresLoaded
    const [p] = await Promise.all([paid.plan(), loadTickets()])
    plan.value = p
    if (features.value.checkout) sub.value = await paid.subscription()
  } catch (e) { loadErr.value = e instanceof ApiError ? e.message : '読み込めませんでした' }
}
onMounted(async () => {
  // サイト管理の利用状況に出す表示の数（#379）。数えられなくてもこの画面は止めない
  try { if (planViewToday()) api.planView().catch(() => {}) } catch { /* localStorage が使えない・満杯 */ }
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

</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <SettingsTabs>
      <header class="ph">
        <div class="ph-t">
          <h1>プラン</h1>
          <p class="ph-lead">今ある機能はすべて無料で使えます。容量や連携を増やしたい場合に選んでください。</p>
        </div>
      </header>
      <p v-if="loadErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ loadErr }}</p>
      <div class="acct-stack">
        <LiveStatus as="section" class="card ac-granted" :aria-labelledby="justGranted ? 'h-gr' : undefined">
          <div v-if="justGranted" class="card-b ac-acts">
            <p id="h-gr" class="grow"><strong>招待特典のチケットを受け取り済み</strong></p>
            <button class="btn primary" type="button" :disabled="busy" @click="use(justGranted)">今すぐ使用</button>
            <button class="btn" type="button" @click="justGranted = null">あとで</button>
          </div>
        </LiveStatus>

        <section v-if="unused.length || pending" class="card ac-ticket" aria-labelledby="h-ticket">
          <div class="card-b ac-ticket-in">
            <span class="ac-kind" aria-hidden="true"><Icon name="gift" size="sm" /></span>
            <div class="grow">
              <h2 id="h-ticket">チケット <span class="num">{{ unused.length }}</span> 枚</h2>
              <p class="small muted">{{ subTier === 500 ? `1 枚で次回の請求日を ${days} 日後に変更` : `1 枚で 500 円プランを ${days} 日間` }}</p>
              <p class="small muted">招待コードの登録とメールアドレスの確認は「招待とチケット」で行えます。</p>
            </div>
            <div class="ac-acts">
              <button v-if="unused.length" class="btn primary" type="button" :disabled="busy" @click="use()">チケットを使用</button>
              <RouterLink class="btn" to="/settings/invite"><Icon name="gift" size="sm" />招待とチケット</RouterLink>
            </div>
          </div>
        </section>

        <section v-if="plan" class="card" aria-labelledby="h-now">
          <div class="card-h">
            <h2 id="h-now">現在のプラン</h2>
            <span v-if="features.checkout && sub?.status" class="small muted num">{{ sub.cancel_at_period_end ? `${nextBill} に解約` : `次回の請求日 ${nextBill}` }}</span>
            <span v-else-if="plan.tier && until" class="small muted num">{{ until }} まで</span>
          </div>
          <div class="card-b stack">
            <div class="row wrap">
              <strong class="grow ac-plan-name">{{ current?.name }}</strong>
              <button v-if="features.checkout && sub?.status" class="btn" type="button" :disabled="busy" @click="manage">お支払いの管理</button>
            </div>
            <p class="small muted num">容量 {{ bytesLabel(plan.quota_bytes) }}<template v-if="plan.discord_slots != null"> · Discord 連携サーバー {{ plan.discord_slots }} 件まで</template></p>
          </div>
        </section>

        <section class="card" aria-labelledby="h-plans">
          <div class="card-h"><h2 id="h-plans">プラン一覧</h2><RouterLink v-if="features.tokushoho" class="linkish small" to="/legal/tokushoho">特定商取引法に基づく表記</RouterLink></div>
          <div class="card-b ac-plans">
            <article v-for="p in PLANS" :key="p.tier" class="card plan" :class="{ now: plan?.tier === p.tier }" :aria-current="plan?.tier === p.tier ? 'true' : undefined">
              <h3>{{ p.name }}</h3>
              <p class="price num">{{ p.price }}</p>
              <ul class="items" :aria-label="`${p.name}の内容`">
                <li v-for="it in p.items" :key="it"><Icon name="check" size="sm" /><span>{{ it }}</span></li>
              </ul>
              <div class="plan-foot">
                <span v-if="plan?.tier === p.tier" class="badge ok">利用中</span>
                <span v-if="sub?.pending_tier === p.tier" class="badge">次回の請求日から</span>
                <button v-if="features.checkout && p.tier && p.tier !== subTier && sub?.pending_tier !== p.tier" class="btn" :class="{ primary: !subTier }" type="button" :disabled="busy" @click="ask(p.tier as 300 | 500)">{{ actionLabel(p.tier) }}</button>
              </div>
            </article>
          </div>
        </section>
        <p v-if="!features.billing" class="small muted">有料プランは利用不可</p>
      </div>
    </SettingsTabs>
    <dialog ref="dlg" class="ac-confirm" aria-labelledby="cf-h" @close="confirmTier = null">
      <form v-if="confirmTier" method="dialog" class="stack" @submit.prevent="go">
        <h2 id="cf-h">お申し込みの確認</h2>
        <dl class="ac-cf">
          <dt>プラン</dt><dd>{{ confirmTier }} 円プラン</dd>
          <dt>料金</dt><dd>月額 {{ confirmTier }} 円</dd>
          <dt>更新</dt><dd>毎月自動更新</dd>
          <dt>解約</dt><dd>お支払いの管理からいつでも解約できます。解約後も期間の終わりまで利用できます</dd>
          <template v-if="subTier && confirmTier > subTier"><dt>変更</dt><dd>すぐに切り替わります。差額は日割りで請求します</dd></template>
          <template v-else-if="subTier"><dt>変更</dt><dd>{{ nextBill }} の請求日から切り替え</dd></template>
        </dl>
        <div class="row ac-end">
          <button class="btn" type="button" @click="dlg?.close()">取り消し</button>
          <button class="btn primary" type="submit" :disabled="busy">{{ subTier ? '変更を確定' : 'お支払いへ進む' }}</button>
        </div>
      </form>
    </dialog>
  </main>
</template>
