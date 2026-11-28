<script setup lang="ts">
// 受け取りページの上のバー（mock の boxBar）: ボックスのロゴ・使い方・自分の景品へ・アカウント
import AccountMenu from './AccountMenu.vue'
import Icon from './Icon.vue'
import { user } from '../store/session.ts'
</script>

<template>
  <header class="pub-top box-top">
    <div class="wrap">
      <RouterLink class="logo" to="/me" aria-label="ボックス 自分の景品へ"><Icon name="box" size="lg" /><span class="brand-t">ボックス</span></RouterLink>
      <span class="od-fill" />
      <RouterLink class="btn quiet hide-sm" to="/guide">使い方</RouterLink>
      <RouterLink class="btn quiet" to="/me" aria-label="自分の景品へ"><Icon name="back" size="sm" /><span class="hide-sm" aria-hidden="true">自分の景品へ</span></RouterLink>
      <AccountMenu v-if="user" />
      <RouterLink v-else class="btn" to="/login">ログイン</RouterLink>
    </div>
  </header>
</template>
