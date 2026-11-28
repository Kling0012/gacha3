<script setup lang="ts">
// X でメールアドレスが返らなかった人（2026-11-24 q-x-noemail=A）: メールアドレスを入れて確認コードで確かめるまでアカウントは作らない。
// 作成のページで同意せずに来た人（agreed=1 なし）は、作成の直前に規約の同意を求める（#306）。
import { ref } from 'vue'
import TermsBox from '../../components/TermsBox.vue'
import { TERMS_REQUIRED } from '../../domain/oauth.ts'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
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
  <main id="main" class="page" tabindex="-1">
    <header class="bar"><h1>メールアドレスの登録</h1></header>
    <form v-if="!sent" class="stack" @submit.prevent="send">
      <label class="field">メールアドレス
        <input v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required />
      </label>
      <p v-if="err" class="err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>
      <button class="btn primary big" type="submit" :disabled="busy || !email || !pending">確認コードを送信</button>
    </form>
    <form v-else class="stack" @submit.prevent="verify">
      <p class="small muted">{{ email }} に確認コードを送信しました</p>
      <label class="field">確認コード
        <input v-model="code" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" required />
      </label>
      <p v-if="err" class="err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>
      <TermsBox v-if="needTerms" v-model="agreed" :invalid="!!err && !agreed" />
      <button class="btn primary big" type="submit" :disabled="busy || code.length < 6">アカウント作成</button>
    </form>
  </main>
</template>
