<script setup lang="ts">
// 外部ログインから同意せずに戻った人のアカウント作成（#306）。同意するまでアカウントは作らない。
// 見せ方はアカウント作成のページと同じ（規約の小窓・同意する・アカウント作成）。
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PubShell from '../../components/PubShell.vue'
import Icon from '../../components/Icon.vue'
import TermsBox from '../../components/TermsBox.vue'
import { ApiError } from '../../api/index.ts'
import { paid } from '../../api/paid.ts'
import { user } from '../../store/session.ts'
import { TERMS_REQUIRED } from '../../domain/oauth.ts'

const route = useRoute()
const router = useRouter()
const pending = typeof route.query.pending === 'string' ? route.query.pending : ''
const agreed = ref(false)
const err = ref(pending ? '' : '確認の期限が切れました。もう一度ログインしてください')
const busy = ref(false)

async function submit() {
  err.value = ''
  if (!agreed.value) { err.value = TERMS_REQUIRED; return }
  busy.value = true
  try { const r = await paid.oauthPendingTerms(pending); user.value = r.user; router.replace(r.next || '/p') }
  catch (e) { err.value = e instanceof ApiError ? e.message : '通信できませんでした' } finally { busy.value = false }
}
</script>

<template>
  <PubShell narrow>
    <form class="card auth-card" novalidate @submit.prevent="submit">
      <div class="card-b">
        <RouterLink class="linkish up" to="/login"><Icon name="back" size="sm" />ログインへ</RouterLink>
        <h1>アカウント作成</h1>
        <TermsBox v-model="agreed" :invalid="!!err && !agreed" />
        <p v-if="err" class="err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>
        <button class="btn primary big block" type="submit" :disabled="busy || !pending">アカウント作成</button>
      </div>
    </form>
  </PubShell>
</template>
