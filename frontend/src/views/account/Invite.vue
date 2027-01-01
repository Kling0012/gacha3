<script setup lang="ts">
// 設定の招待とチケット（/settings/invite、docs/design/mock の viewInviteAcct）: 自分の招待コード・チケット・招待コードの登録。
// BILLING_ENABLED の設置だけ（メニューから出る）。招待リンクから来た人（/plan?invite=）は router.ts でここへ。
// 文と動きは #362 の決まり（domain/plan.ts）のまま。付与の直後は「今すぐ使用」を 1 回出す
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import Icon from '../../components/Icon.vue'
import SettingsTabs from '../../components/SettingsTabs.vue'
import { useTickets } from '../../components/account/tickets.ts'
import { ApiError } from '../../api/index.ts'
import { paid, type BillingSub } from '../../api/paid.ts'
import { INVITE_RESULT, looksLikeCode, signupInviteToast } from '../../domain/plan.ts'
import { features, featuresLoaded } from '../../store/features.ts'
import { copyText, toast } from '../../toast.ts'
import { useConfirm } from '../../composables/confirm.ts'

const { confirm } = useConfirm()

const route = useRoute()
const loadErr = ref('')
const off = ref(false)
const sub = ref<BillingSub | null>(null)
const subTier = computed(() => (sub.value && sub.value.status ? sub.value.tier : 0))
const { invite, days, justGranted, busy, unused, full, loadTickets, run, use } = useTickets(load)

const code = ref(typeof route.query.invite === 'string' ? route.query.invite : '')
const codeMsg = ref('')
const verifyCode = ref('')
const verifyMsg = ref('')
const sent = ref(false)

async function load() {
  loadErr.value = ''
  await featuresLoaded
  off.value = !features.value.billing
  if (off.value) return
  try {
    await loadTickets()
    if (features.value.checkout) sub.value = await paid.subscription()
  } catch (e) { loadErr.value = e instanceof ApiError ? e.message : '読み込めませんでした' }
}
onMounted(load)

async function copy(kind: 'code' | 'link') {
  if (!invite.value) return
  if (await copyText(kind === 'code' ? invite.value.code : invite.value.link)) toast(kind === 'code' ? '招待コードをコピーしました' : '招待リンクをコピーしました')
}
async function regenerate() {
  if (!await confirm({
    title: '招待コードを再発行しますか？',
    message: '今のコードは使用できなくなります。',
    confirmLabel: '再発行する',
    tone: 'danger',
  })) return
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
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <SettingsTabs>
      <header class="ph">
        <div class="ph-t">
          <h1>招待とチケット</h1>
          <p class="ph-lead">メールアドレスを確認すると、招待した人と招待された人にチケットが 1 枚ずつ届きます。</p>
        </div>
      </header>
      <p v-if="loadErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ loadErr }}</p>
      <p v-else-if="off" class="small muted">招待とチケットは利用不可</p>
      <div v-else-if="invite" class="acct-stack">
        <section v-if="justGranted" class="card ac-granted" role="status" aria-labelledby="h-gr">
          <div class="card-b ac-acts">
            <p id="h-gr" class="grow"><strong>招待特典のチケットを受け取り済み</strong></p>
            <button class="btn primary" type="button" :disabled="busy" @click="use(justGranted)">今すぐ使用</button>
            <button class="btn" type="button" @click="justGranted = null">あとで</button>
          </div>
        </section>

        <section class="card" aria-labelledby="h-code">
          <div class="card-h"><h2 id="h-code">自分の招待コード</h2></div>
          <div class="card-b stack">
            <p class="ac-code num" aria-label="あなたの招待コード">{{ invite.code }}</p>
            <div class="ac-acts">
              <button class="btn primary" type="button" :disabled="full" @click="copy('code')"><Icon name="copy" size="sm" />コードをコピー</button>
              <button class="btn" type="button" :disabled="full" @click="copy('link')"><Icon name="link" size="sm" />リンクをコピー</button>
              <button class="btn quiet" type="button" :disabled="busy" @click="regenerate">再発行</button>
            </div>
            <p class="small num" :class="{ muted: !full }">使用 {{ invite.used }} / {{ invite.max_uses }} 人<template v-if="full">・上限に達しました</template></p>
            <p class="small muted">リンクを開くと、アカウント作成の画面にコードが入ります。</p>
          </div>
        </section>

        <section class="card" aria-labelledby="h-ticket">
          <div class="card-h"><h2 id="h-ticket">チケット</h2><span class="small muted num">{{ unused.length }} 枚</span></div>
          <div class="card-b stack">
            <p class="small">{{ subTier === 500 ? `1 枚で次回の請求日を ${days} 日後に変更` : `1 枚で 500 円プランを ${days} 日間` }}</p>
            <p class="small muted">チケットに期限はありません。</p>
            <button class="btn primary start" type="button" :disabled="busy || !unused.length" @click="use()">チケットを使用</button>
          </div>
          <div v-if="!invite.email_verified" class="card-b stack ac-foot-b">
            <h3 class="small">メールアドレスの確認</h3>
            <p class="small muted">確認後に招待特典を受け取り</p>
            <button v-if="!sent" class="btn start" type="button" :disabled="busy" @click="send"><Icon name="mail" size="sm" />確認コードを送信</button>
            <form v-else class="row wrap ac-acts" @submit.prevent="verify">
              <label class="field ac-narrow">確認コード
                <input v-model="verifyCode" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" />
              </label>
              <button class="btn primary" type="submit" :disabled="busy || verifyCode.length < 6">確認</button>
            </form>
            <p v-if="verifyMsg" class="err" role="alert"><Icon name="alert" size="sm" />{{ verifyMsg }}</p>
          </div>
        </section>

        <section class="card" aria-labelledby="h-apply">
          <div class="card-h"><h2 id="h-apply">招待コードの登録</h2></div>
          <div class="card-b stack">
            <p v-if="invite.received" class="ac-okline"><Icon name="check" size="sm" />登録済み</p>
            <template v-else>
              <p class="small muted">アカウント作成のときに入力しなかった場合は、ここで入力できます。期限はありません。</p>
              <form class="ac-acts" @submit.prevent="apply">
                <label class="field ac-narrow">招待コード
                  <input v-model="code" name="invite" class="num" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="12" placeholder="K7PM-Q4XA" />
                </label>
                <button class="btn" type="submit" :disabled="busy || !code">登録</button>
              </form>
            </template>
            <p v-if="codeMsg" class="small" role="status">{{ codeMsg }}</p>
          </div>
        </section>
      </div>
    </SettingsTabs>
  </main>
</template>
