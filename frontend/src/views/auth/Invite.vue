<script setup lang="ts">
import TermsBox from '../../components/TermsBox.vue'
import FormField from '../../components/FormField.vue'
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PubShell from '../../components/PubShell.vue'
import Icon from '../../components/Icon.vue'
import { api, ApiError, type InviteValidate } from '../../api/index.ts'
import { registrationOpen, user } from '../../store/session.ts'
import { toast } from '../../toast.ts'
import { TERMS_REQUIRED } from '../../domain/oauth.ts'
import { useFieldValidation } from '../../composables/formValidation.ts'

const route = useRoute()
const router = useRouter()
const formEl = ref<HTMLFormElement>()
const v = useFieldValidation<'email' | 'password' | 'agreed'>(formEl)
const token = () => (typeof route.query.token === 'string' ? route.query.token : '')
const inv = ref<InviteValidate | null>(null)
const loadError = ref('')
const email = ref('')
const username = ref('')
const password = ref('')
const showPw = ref(false)
const error = ref('')
const busy = ref(false)

watch(() => route.query.token, async () => {
  inv.value = null
  loadError.value = ''
  v.clearAll()
  if (!token()) { loadError.value = '招待が見つかりません'; return }
  try {
    inv.value = await api.inviteValidate(token())
    if (!inv.value.valid) loadError.value = inv.value.message ?? '招待が無効です'
  } catch (e) {
    loadError.value = e instanceof ApiError ? e.message : '読み込めませんでした'
  }
}, { immediate: true })

const agreed = ref(false)
async function submit() {
  error.value = ''
  const ok = v.validate({
    email: !inv.value?.has_email
      ? () => {
          const s = email.value.trim()
          if (!s) return 'メールアドレスを入力してください'
          if (!/^\S+@\S+$/.test(s)) return 'メールアドレスの形式が正しくありません'
          return null
        }
      : undefined,
    password: () => {
      if (!password.value) return 'パスワードを入力してください'
      if (password.value.length < 8) return 'パスワードは 8 文字以上です'
      return null
    },
    agreed: () => (!agreed.value ? TERMS_REQUIRED : null),
  })
  if (!ok) return
  busy.value = true
  try {
    user.value = await api.inviteRegister({ token: token(), password: password.value, email: inv.value?.has_email ? undefined : email.value.trim(), username: username.value || undefined, agree_terms: true })
    toast('登録しました')
    router.replace('/p')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '通信できませんでした'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <PubShell narrow>
    <div v-if="!inv && !loadError" class="card auth-card" aria-busy="true">
      <div class="card-b">
        <h1>招待</h1>
        <span class="sr-only" role="status">読み込み中</span>
        <div v-for="i in 3" :key="i" class="sk sk-in" />
      </div>
    </div>

    <div v-else-if="loadError" class="card auth-card">
      <div class="card-b empty">
        <Icon name="mail" />
        <h1>{{ loadError }}</h1>
        <RouterLink v-if="registrationOpen" class="btn primary" to="/signup">アカウント作成</RouterLink>
        <RouterLink class="linkish" to="/"><Icon name="back" size="sm" />トップへ</RouterLink>
      </div>
    </div>

    <form v-else-if="inv" ref="formEl" class="card auth-card" novalidate @submit.prevent="submit">
      <div class="card-b">
        <RouterLink class="linkish up" to="/"><Icon name="back" size="sm" />トップへ</RouterLink>
        <h1>招待</h1>
        <p class="small muted">招待されたアカウントを作成します。</p>
        <div v-if="inv.has_email" class="field">
          <span>メールアドレス</span>
          <span class="num mail">{{ inv.invite_email }}</span>
        </div>
        <FormField v-else id="iv-email" label="メールアドレス" required :error="v.errors.email">
          <template #default="{ id, describedBy, invalid }">
            <input :id="id" v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required
              :aria-invalid="invalid" :aria-describedby="describedBy" @input="v.clear('email')" />
          </template>
        </FormField>
        <FormField id="iv-name" label="ユーザー名" hint-id="iv-name-h" hint="参加者には表示されません。後で変更できます。">
          <template #default="{ id, describedBy }">
            <input :id="id" v-model="username" name="username" autocomplete="nickname" maxlength="40" :aria-describedby="describedBy" />
          </template>
        </FormField>
        <FormField id="iv-pass" label="パスワード" required :error="v.errors.password" hint-id="pw-rule" hint="8 文字以上">
          <template #default="{ id, describedBy, invalid }">
            <span class="pw">
              <input :id="id" v-model="password" name="password" :type="showPw ? 'text' : 'password'" minlength="8" maxlength="100" required autocomplete="new-password"
                :aria-invalid="invalid" :aria-describedby="describedBy" @input="v.clear('password')" />
              <button class="btn icon" type="button" :aria-label="showPw ? 'パスワードを隠す' : 'パスワードを表示'" :aria-pressed="showPw" @click="showPw = !showPw"><Icon :name="showPw ? 'eyeOff' : 'eye'" /></button>
            </span>
          </template>
        </FormField>
        <TermsBox v-model="agreed" :error="v.errors.agreed" error-id="iv-terms-err" @update:model-value="v.clear('agreed')" />
        <p v-if="error" class="err" role="alert"><Icon name="alert" size="sm" />{{ error }}</p>
        <button class="btn primary big block" type="submit" :disabled="busy">アカウント作成</button>
      </div>
    </form>
  </PubShell>
</template>

<style scoped>
.mail { display: flex; align-items: center; min-height: var(--tap); font-weight: 400; font-size: var(--text-md); overflow-wrap: anywhere; }
.sk-in { height: var(--tap); }
</style>
