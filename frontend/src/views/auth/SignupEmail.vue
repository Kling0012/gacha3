<script setup lang="ts">
// X でメールアドレスが返らなかった人（2026-11-24 q-x-noemail=A）: メールアドレスを入れて確認コードで確かめるまでアカウントは作らない。
// 提供元でメールの確認が済んでいない人（why=unverified、#425）も同じ流れ。
// 作成のページで同意せずに来た人（agreed=1 なし）は、作成の直前に規約の同意を求める（#306）。
import { ref } from 'vue'
import TermsBox from '../../components/TermsBox.vue'
import FormField from '../../components/FormField.vue'
import { pendingEmailNote, TERMS_REQUIRED } from '../../domain/oauth.ts'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import PubShell from '../../components/PubShell.vue'
import { ApiError } from '../../api/index.ts'
import { paid } from '../../api/paid.ts'
import { user } from '../../store/session.ts'
import { useFieldValidation } from '../../composables/formValidation.ts'

const route = useRoute()
const router = useRouter()
const sendFormEl = ref<HTMLFormElement>()
const verifyFormEl = ref<HTMLFormElement>()
const sv = useFieldValidation<'email'>(sendFormEl)
const vv = useFieldValidation<'code' | 'agreed'>(verifyFormEl)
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
  err.value = ''
  const ok = sv.validate({
    email: () => {
      const s = email.value.trim()
      if (!s) return 'メールアドレスを入力してください'
      if (!/^\S+@\S+$/.test(s)) return 'メールアドレスの形式が正しくありません'
      return null
    },
  })
  if (!ok) return
  busy.value = true
  try { pending.value = (await paid.oauthPendingEmail(pending.value, email.value.trim())).pending; sent.value = true; vv.clearAll() }
  catch (e) { err.value = e instanceof ApiError ? e.message : '送信できませんでした' } finally { busy.value = false }
}
async function verify() {
  err.value = ''
  const ok = vv.validate({
    code: () => {
      const s = code.value.trim()
      if (!s) return '確認コードを入力してください'
      if (!/^\d{6}$/.test(s)) return '確認コードは 6 桁の数字です'
      return null
    },
    agreed: needTerms ? () => (!agreed.value ? TERMS_REQUIRED : null) : undefined,
  })
  if (!ok) return
  busy.value = true
  // 招待のチケットがその場で付いた人は next がプランのページ（「今すぐ使用」を 1 回出す）
  try { const r = await paid.oauthPendingVerify(pending.value, code.value.trim(), needTerms && agreed.value); user.value = r.user; router.replace(r.next || '/p') }
  catch (e) { err.value = e instanceof ApiError ? e.message : '確認できませんでした' } finally { busy.value = false }
}
function backToEmail() {
  sent.value = false
  code.value = ''
  err.value = ''
  vv.clearAll()
}
</script>

<template>
  <PubShell narrow>
    <form v-if="!sent" ref="sendFormEl" class="card auth-card" novalidate @submit.prevent="send">
      <div class="card-b">
        <h1>メールアドレスの登録</h1>
        <p class="small muted">{{ note }}</p>
        <FormField id="se-email" label="メールアドレス" required :error="sv.errors.email">
          <template #default="{ id, describedBy, invalid }">
            <input :id="id" v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required
              :aria-invalid="invalid" :aria-describedby="describedBy" @input="sv.clear('email')" />
          </template>
        </FormField>
        <p v-if="err" class="err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>
        <button class="btn primary big block" type="submit" :disabled="busy || !pending">確認コードを送信</button>
      </div>
    </form>
    <form v-else ref="verifyFormEl" class="card auth-card" novalidate @submit.prevent="verify">
      <div class="card-b">
        <h1>メールアドレスの登録</h1>
        <p class="small"><strong>{{ email }}</strong> に 6 桁の確認コードを送りました。</p>
        <FormField id="se-code" label="確認コード" required :error="vv.errors.code">
          <template #default="{ id, describedBy, invalid }">
            <input :id="id" v-model="code" class="num" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" required
              :aria-invalid="invalid" :aria-describedby="describedBy" @input="vv.clear('code')" />
          </template>
        </FormField>
        <TermsBox v-if="needTerms" v-model="agreed" :error="vv.errors.agreed" error-id="se-terms-err" @update:model-value="vv.clear('agreed')" />
        <p v-if="err" class="err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>
        <button class="btn primary big block" type="submit" :disabled="busy">アカウント作成</button>
        <button class="linkish" type="button" @click="backToEmail">メールアドレスを修正</button>
      </div>
    </form>
  </PubShell>
</template>
