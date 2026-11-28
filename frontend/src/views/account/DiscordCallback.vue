<script setup lang="ts">
// Discord で Bot を招待したあと戻ってくる所。code をサーバーで確かめて、設定ページ（/discord）へ。
// 古いイベントの画面から出した招待も同じページへ（Discord は配信者に 1 つ）。
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import { api } from '../../api/index.ts'
import { errText } from '../../components/account/util.ts'
import SettingsTabs from '../../components/SettingsTabs.vue'

const route = useRoute()
const router = useRouter()
const error = ref('')
onMounted(async () => {
  const code = String(route.query.code ?? ''), state = String(route.query.state ?? '')
  if (!code || !state) { error.value = route.query.error ? '招待を取り消しました' : '招待の確認ができませんでした'; return }
  try { await api.discordLink(code, state); router.replace('/discord') } catch (e) { error.value = errText(e, '招待の確認ができませんでした') }
})
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <SettingsTabs>
      <div class="card empty ac-empty" role="status">
        <template v-if="error"><Icon name="alert" /><h1 class="ac-cb-h">{{ error }}</h1><RouterLink class="btn" to="/discord">Discord 連携へ</RouterLink></template>
        <template v-else><span class="ac-spin" aria-hidden="true" /><h1 class="ac-cb-h">Discord と連携中</h1><p class="small muted">この画面を閉じずにお待ちください。</p></template>
      </div>
    </SettingsTabs>
  </main>
</template>
