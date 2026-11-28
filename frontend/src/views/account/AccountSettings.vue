<script setup lang="ts">
// 設定のアカウント（/settings/account、docs/design/mock の viewAcct）: ユーザー名の変更とメールアドレス。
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
  <main id="main" class="page" tabindex="-1">
    <SettingsTabs>
      <header class="ph">
        <div class="ph-t">
          <h1>アカウント</h1>
          <p class="ph-lead">ログインに使う情報と、表示される名前です。</p>
        </div>
      </header>
      <div v-if="user" class="acct-stack">
        <section class="card" aria-labelledby="h-name">
          <div class="card-h"><h2 id="h-name">ユーザー名</h2></div>
          <form class="card-b stack" @submit.prevent="save">
            <div class="field">
              <label for="ac-name">ユーザー名<span class="ac-req">必須</span></label>
              <p id="name-hint" class="hint">受け取りページなどの配信者名にも使われます。</p>
              <input id="ac-name" v-model="name" maxlength="100" autocomplete="username" required aria-describedby="name-hint" />
            </div>
            <button class="btn primary start" type="submit" :disabled="busy || !changed || !name.trim()">保存</button>
          </form>
        </section>
        <section class="card" aria-labelledby="h-mail">
          <div class="card-h"><h2 id="h-mail">メールアドレス</h2></div>
          <p class="card-b row"><span class="ac-kind" aria-hidden="true"><Icon name="mail" size="sm" /></span><span class="grow ac-link">{{ user.email }}</span></p>
        </section>
      </div>
    </SettingsTabs>
  </main>
</template>
