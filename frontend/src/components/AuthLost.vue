<script setup lang="ts">
// 認証切れ（2026-11-26）: 操作の途中でログインが切れたら、その場でログインを促す。ログインの後は元の画面に戻る。
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { authLost } from '../api/authFetch.ts'
import { user } from '../store/session.ts'
import { loginTo } from '../domain/auth.ts'

const route = useRoute()
const dlg = ref<HTMLDialogElement>()
// ログインしていたか、ログインが要るページにいた時だけ（ログインしていない人の公開ページでは出さない）
watch(authLost, () => {
  if (!user.value && !route.meta.auth) return
  user.value = null
  if (!dlg.value?.open) dlg.value?.showModal()
})
watch(() => route.fullPath, () => dlg.value?.close())
</script>

<template>
  <dialog ref="dlg" class="auth-lost" aria-labelledby="al-h">
    <div class="stack">
      <h2 id="al-h">ログインの有効期限が切れました</h2>
      <div class="row end">
        <button class="btn" type="button" @click="dlg?.close()">閉じる</button>
        <RouterLink class="btn primary" :to="loginTo(route.fullPath)">ログイン</RouterLink>
      </div>
    </div>
  </dialog>
</template>

<style scoped>
.auth-lost { width: min(440px, calc(100vw - 32px)); padding: var(--space-6); border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-card); color: var(--color-foreground); }
.auth-lost::backdrop { background: rgb(0 0 0 / 0.4); }
.auth-lost h2 { font-size: var(--text-lg); color: var(--color-foreground); }
.end { justify-content: flex-end; }
</style>
