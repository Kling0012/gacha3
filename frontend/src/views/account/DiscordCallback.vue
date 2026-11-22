<script setup lang="ts">
// Discord で Bot を招待したあと戻ってくる所。code をサーバーで確かめて、設定ページ（/discord）へ。
// 古いプロジェクトの画面から出した招待も同じページへ（Discord は配信者に 1 つ）。
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import { api } from '../../api/index.ts'
import { errText } from '../../components/account/util.ts'

const route = useRoute()
const router = useRouter()
const error = ref('')
onMounted(async () => {
  const code = String(route.query.code ?? ''), state = String(route.query.state ?? '')
  if (!code || !state) { error.value = route.query.error ? '招待をやめました' : '招待の確認ができませんでした'; return }
  try { await api.discordLink(code, state); router.replace('/discord') } catch (e) { error.value = errText(e, '招待の確認ができませんでした') }
})
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="bar"><h1>Discord</h1></header>
    <div class="empty">
      <template v-if="error"><Icon name="alert" /><p>{{ error }}</p><RouterLink class="btn" to="/p">プロジェクトへ</RouterLink></template>
      <p v-else class="muted" aria-live="polite">サーバーを確かめています…</p>
    </div>
  </main>
</template>
