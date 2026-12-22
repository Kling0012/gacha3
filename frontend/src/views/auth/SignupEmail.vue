<script setup lang="ts">
// X でメールアドレスが返らなかった人（2026-11-24 q-x-noemail=A）: メールアドレスを入れて確認コードで確かめるまでアカウントは作らない。
// 提供元でメールの確認が済んでいない人（why=unverified、#425）も同じ流れ。
// 作成のページで同意せずに来た人（agreed=1 なし）は、作成の直前に規約の同意を求める（#306）。
import { ref, watch } from 'vue'
import TermsBox from '../../components/TermsBox.vue'
import FormError from '../../components/FormError.vue'
import { useFormError } from '../../composables/formError.ts'
import { pendingEmailNote, TERMS_REQUIRED } from '../../domain/oauth.ts'
import { useRoute, useRouter } from 'vue-router'
import PubShell from '../../components/PubShell.vue'
import { ApiError } from '../../api/index.ts'
import { paid } from '../../api/paid.ts'
import { user } from '../../store/session.ts'

const route = useRoute()
const router = useRouter()
const pending = ref(typeof route.query.pending === 'string' ? route.query.pending : '')
const email = ref('')
const code = ref('')
const sent = ref(false)
const sendErr = useFormError()
const verifyErr = useFormError()
const busy = ref(false)
const needTerms = route.query.agreed !== '1'
const agreed = ref(false)
const note = pendingEmailNote(route.query.why)
watch(email, () => { if (sendErr.message.value) sendErr.clear() })
watch([code, agreed], () => { if (verifyErr.message.value) verifyErr.clear() })

async function send() {
  sendErr.clear(); verifyErr.clear(); busy.value = true
  try { pending.value = (await paid.oauthPendingEmail(pending.value, email.value)).pending; sent.value = true }
  catch (e) { sendErr.set(e instanceof ApiError ? e.message : '送信できませんでした', ['email']) } finally { busy.value = false }
}
async function verify() {
  verifyErr.clear()
  if (needTerms && !agreed.value) { verifyErr.set(TERMS_REQUIRED, ['terms']); return }
  busy.value = true
  // 招待のチケットがその場で付いた人は next がプランのページ（「今すぐ使用」を 1 回出す）
  try { const r = await paid.oauthPendingVerify(pending.value, code.value, needTerms && agreed.value); user.value = r.user; router.replace(r.next || '/p') }
  catch (e) { verifyErr.set(e instanceof ApiError ? e.message : '確認できませんでした', ['code']) } finally { busy.value = false }
}
</script>

<template>
  <PubShell narrow>
    <form v-if="!sent" class="card auth-card" novalidate @submit.prevent="send">
      <div class="card-b">
        <h1>メールアドレスの登録</h1>
        <p class="small muted">{{ note }}</p>
        <div class="field">
          <label for="se-email">メールアドレス<span class="req">必須</span></label>
          <input id="se-email" v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required v-bind="sendErr.fieldAttrs('email')" />
        </div>
        <FormError :error-id="sendErr.errorId" :message="sendErr.message.value" />
        <button class="btn primary big block" type="submit" :disabled="busy || !email || !pending">確認コードを送信</button>
      </div>
    </form>
    <form v-else class="card auth-card" novalidate @submit.prevent="verify">
      <div class="card-b">
        <h1>メールアドレスの登録</h1>
        <p class="small"><strong>{{ email }}</strong> に 6 桁の確認コードを送りました。</p>
        <div class="field">
          <label for="se-code">確認コード<span class="req">必須</span></label>
          <input id="se-code" v-model="code" class="num" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" required v-bind="verifyErr.fieldAttrs('code')" />
        </div>
        <TermsBox v-if="needTerms" v-model="agreed" :invalid="verifyErr.isInvalid('terms')" :described-by="verifyErr.describedBy('terms')" />
        <FormError :error-id="verifyErr.errorId" :message="verifyErr.message.value" />
        <button class="btn primary big block" type="submit" :disabled="busy || code.length < 6">アカウント作成</button>
        <button class="linkish" type="button" @click="sent = false; code = ''; verifyErr.clear()">メールアドレスを修正</button>
      </div>
    </form>
  </PubShell>
</template>
