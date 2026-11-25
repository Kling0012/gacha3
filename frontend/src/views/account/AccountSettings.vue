<script setup lang="ts">
// 設定のアカウントのタブ（/settings/account、2026-11-25）: ユーザー名の変更とメールアドレス。
// ユーザー名は作成の時の欄と同じで、受け取りページなどの配信者名にも使われる。空白は打ったまま残す。
import { computed, ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import SettingsTabs from '../../components/SettingsTabs.vue'
import { ApiError } from '../../api/index.ts'
import { paid } from '../../api/paid.ts'
import { user } from '../../store/session.ts'
import { toast } from '../../toast.ts'

const name = ref(user.value?.username ?? '')
watch(() => user.value?.username, (v) => { if (!busy.value) name.value = v ?? '' })
const busy = ref(false)
const changed = computed(() => name.value !== (user.value?.username ?? ''))
async function save() {
  busy.value = true
  try {
    const r = await paid.setUsername(name.value)
    if (user.value) user.value = { ...user.value, username: r.username }
    toast('ユーザー名を変更しました')
  } catch (e) { toast(e instanceof ApiError ? e.message : '変更できませんでした') }
  finally { busy.value = false }
}
</script>

<template>
  <main id="main" class="page wide" tabindex="-1">
    <header class="bar"><h1>設定</h1></header>
    <SettingsTabs />
    <div v-if="user" class="cols">
      <section class="panel" aria-labelledby="h-name">
        <h2 id="h-name">ユーザー名</h2>
        <form class="row" @submit.prevent="save">
          <label class="grow"><span class="sr-only">ユーザー名</span><input v-model="name" maxlength="100" autocomplete="username" required /></label>
          <button class="btn primary" type="submit" :disabled="busy || !changed || !name.trim()">保存</button>
        </form>
      </section>
      <section class="panel" aria-labelledby="h-mail">
        <h2 id="h-mail">メールアドレス</h2>
        <p class="row mail"><Icon name="mail" size="sm" />{{ user.email }}</p>
      </section>
    </div>
  </main>
</template>

<style scoped>
.cols { display: grid; gap: var(--space-3); }
@media (min-width: 900px) { .cols { grid-template-columns: 3fr 2fr; align-items: start; } }
.panel { display: grid; gap: var(--space-3); padding: var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
.panel h2 { font-size: var(--text-md); }
.grow { flex: 1; min-width: 0; }
.grow input { width: 100%; }
.mail { overflow-wrap: anywhere; }
</style>
