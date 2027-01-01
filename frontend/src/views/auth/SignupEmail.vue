<script setup lang="ts">
// X でメールアドレスが返らなかった人（2026-11-24 q-x-noemail=A）: メールアドレスを入れて確認コードで確かめるまでアカウントは作らない。
// 提供元でメールの確認が済んでいない人（why=unverified、#425）も同じ流れ。
// 作成のページで同意せずに来た人（agreed=1 なし）は、作成の直前に規約の同意を求める（#306）。
import { ref } from 'vue'
import TermsBox from '../../components/TermsBox.vue'
import { pendingEmailNote, TERMS_REQUIRED } from '../../domain/oauth.ts'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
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
const err = ref('')
const busy = ref(false)
const needTerms = route.query.agreed !== '1'
const agreed = ref(false)
const note = pendingEmailNote(route.query.why)

async function send() {
  err.value = ''; busy.value = true
  try { pending.value = (await paid.oauthPendingEmail(pending.value, email.value)).pending; sent.value = true }
  catch (e) { err.value = e instanceof ApiError ? e.message : '送信できませんでした' } finally { busy.value = false }
}
async function verify() {
  err.value = ''
  if (needTerms && !agreed.value) { err.value = TERMS_REQUIRED; return }
  busy.value = true
  // 招待のチケットがその場で付いた人は next がプランのページ（「今すぐ使用」を 1 回出す）
  try { const r = await paid.oauthPendingVerify(pending.value, code.value, needTerms && agreed.value); user.value = r.user; router.replace(r.next || '/p') }
  catch (e) { err.value = e instanceof ApiError ? e.message : '確認できませんでした' } finally { busy.value = false }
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
          <input id="se-email" v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required
            :aria-invalid="!!err" :aria-describedby="err ? 'se-email-err' : undefined" />
        </div>
        <p id="se-email-err" class="err" role="alert"><template v-if="err"><Icon name="alert" size="sm" />{{ err }}</template></p>
        <button class="btn primary big block" type="submit" :disabled="busy || !email || !pending">確認コードを送信</button>
      </div>
    </form>
    <form v-else class="card auth-card" novalidate @submit.prevent="verify">
      <div class="card-b">
        <h1>メールアドレスの登録</h1>
        <p class="small"><strong>{{ email }}</strong> に 6 桁の確認コードを送りました。</p>
        <div class="field">
          <label for="se-code">確認コード<span class="req">必須</span></label>
          <input id="se-code" v-model="code" class="num" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" required
            :aria-invalid="!!err && (!needTerms || agreed)" :aria-describedby="err && (!needTerms || agreed) ? 'se-code-err' : undefined" />
        </div>
        <TermsBox v-if="needTerms" v-model="agreed" :invalid="!!err && !agreed" :described-by="err && !agreed ? 'se-code-err' : undefined" />
        <p id="se-code-err" class="err" role="alert"><template v-if="err"><Icon name="alert" size="sm" />{{ err }}</template></p>
        <button class="btn primary big block" type="submit" :disabled="busy || code.length < 6">アカウント作成</button>
        <button class="linkish" type="button" @click="sent = false; code = ''; err = ''">メールアドレスを修正</button>
      </div>
    </form>
  </PubShell>
</template>
