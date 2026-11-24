<script setup lang="ts">
// プランのページ（2026-11-24 設計案 v13）: プラン一覧・メールアドレスの確認・招待コード・チケット。
// BILLING_ENABLED の設置だけ（メニューから出る）。申し込みのボタンは決済の段で PlanCheckout に入る。
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import Icon from '../../components/Icon.vue'
import { ApiError } from '../../api/index.ts'
import { paid, type InviteCode, type MyPlan, type Ticket } from '../../api/paid.ts'
import { INVITE_RESULT, PLANS, bytesLabel, looksLikeCode } from '../../domain/plan.ts'
import { features } from '../../store/features.ts'
import { copyText, toast } from '../../toast.ts'

const route = useRoute()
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

const unused = computed(() => tickets.value.filter((t) => !t.used_at))
const until = computed(() => plan.value?.ends_at ? new Date(plan.value.ends_at).toLocaleDateString('ja-JP') : '')

async function load() {
  loadErr.value = ''
  try {
    const [p, i, t] = await Promise.all([paid.plan(), paid.inviteCode(), paid.tickets()])
    plan.value = p; invite.value = i; tickets.value = t.tickets; days.value = t.days
  } catch (e) { loadErr.value = e instanceof ApiError ? e.message : '読み込めませんでした' }
}
onMounted(load)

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
    codeMsg.value = INVITE_RESULT[r.status] ?? '登録できませんでした'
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
    if (r?.used) { justGranted.value = null; toast(`500 円プランを ${days.value} 日間追加しました`); await load() }
  } catch (e) { toast(e instanceof ApiError ? e.message : '使用できませんでした') }
}
</script>

<template>
  <main id="main" class="page wide" tabindex="-1">
    <header class="bar"><h1>プラン</h1></header>
    <p v-if="loadErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ loadErr }}</p>

    <div v-if="justGranted" class="granted" role="status">
      <p class="grow">招待特典のチケットを受け取りました</p>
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
        <p v-if="plan?.tier === p.tier && p.tier && until" class="small muted">{{ until }} まで</p>
      </article>
    </section>
    <p v-if="plan" class="small muted">容量 {{ bytesLabel(plan.quota_bytes) }}<template v-if="plan.discord_slots != null"> ・ Discord 連携サーバー {{ plan.discord_slots }} 件</template></p>

    <div class="cols">
      <section class="panel" aria-labelledby="h-invite">
        <h2 id="h-invite">招待コード</h2>
        <template v-if="invite">
          <p class="code num" aria-label="あなたの招待コード">{{ invite.code }}</p>
          <div class="row wrap">
            <button class="btn primary" type="button" @click="copy('code')"><Icon name="copy" size="sm" />コードをコピー</button>
            <button class="btn" type="button" @click="copy('link')"><Icon name="link" size="sm" />リンクをコピー</button>
            <button class="btn quiet" type="button" :disabled="busy" @click="regenerate">再発行</button>
          </div>
          <p class="small muted num">使用 {{ invite.used }} / {{ invite.max_uses }} 人</p>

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
        <p class="small muted">1 枚で 500 円プランを {{ days }} 日間</p>

        <template v-if="invite && !invite.email_verified">
          <h3 class="sub-h">メールアドレスの確認</h3>
          <p class="small muted">確認すると招待特典を受け取れる</p>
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
    <p v-if="!features.billing" class="small muted">この設置では有料プランを利用できない</p>
  </main>
</template>

<style scoped>
.plans { display: grid; gap: var(--space-3); grid-template-columns: 1fr; }
@media (min-width: 720px) { .plans { grid-template-columns: repeat(3, 1fr); } }
.plan { display: grid; align-content: start; gap: var(--space-2); padding: var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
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
.granted { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); margin-bottom: var(--space-4); padding: var(--space-3) var(--space-4); background: var(--color-card); border: 1px solid var(--color-primary); border-radius: var(--radius-lg); }
.granted .grow { flex: 1; min-width: 12em; font-weight: 700; }
</style>
