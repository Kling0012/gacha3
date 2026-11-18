<script setup lang="ts">
import { registrationOpen, user } from '../store/session.ts'
</script>

<template>
  <main class="page top">
    <div class="hero">
      <svg class="mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="9" fill="var(--accent)" /><circle cx="16" cy="16" r="7" fill="none" stroke="#fff" stroke-width="3" /></svg>
      <h1 translate="no">ガチャボックス</h1>

      <figure class="preview" aria-hidden="true">
        <div class="pv-head"><span>リスナーA</span><span class="muted num">11連 · 3,000pt</span></div>
        <div class="pv-row"><span class="chip" style="--c:#d97706">SSR</span><span>ボイス「ただいま」</span><span class="badge accent">NEW</span></div>
        <div class="pv-row"><span class="chip" style="--c:#7c3aed">SR</span><span>ロック画面</span></div>
        <div class="pv-row"><span class="chip" style="--c:#2563eb">R</span><span>壁紙 A</span><span class="muted num">×3</span></div>
        <div class="pv-row"><span class="chip" style="--c:#64748b">N</span><span>スタンプ</span><span class="muted num">×6</span></div>
      </figure>
    </div>

    <nav class="actions" aria-label="はじめかた">
      <RouterLink class="btn primary big" to="/local">登録なしで試す</RouterLink>
      <div class="grid2">
        <RouterLink v-if="registrationOpen && !user" class="btn" to="/signup">はじめる</RouterLink>
        <RouterLink v-if="!user" class="btn" :class="{ wide: !registrationOpen }" to="/login">ログイン</RouterLink>
        <RouterLink v-else class="btn wide" to="/local">{{ user.username ?? user.email }} のガチャ</RouterLink>
      </div>
    </nav>

    <p class="foot small"><RouterLink to="/dl/demo">受け取りページの見本</RouterLink></p>
  </main>
</template>

<style scoped>
.top { min-height: 100dvh; display: grid; grid-template-rows: 1fr auto auto; gap: 24px; padding-top: max(48px, env(safe-area-inset-top)); }
.hero { display: grid; justify-items: center; align-content: center; gap: 16px; }
.mark { width: 48px; height: 48px; }
.hero h1 { font-size: 28px; }
.preview { width: 100%; max-width: 340px; margin: 16px 0 0; padding: 12px 14px; border: 1px solid var(--line); border-radius: 16px; display: grid; gap: 8px; font-size: 14px; box-shadow: 0 1px 0 var(--line), 0 12px 32px -16px rgb(0 0 0 / .18); }
.pv-head { display: flex; justify-content: space-between; font-weight: 600; padding-bottom: 6px; border-bottom: 1px solid var(--line); }
.pv-row { display: grid; grid-template-columns: 48px 1fr auto; align-items: center; gap: 8px; }
.actions { display: grid; gap: 8px; }
.wide { grid-column: 1 / -1; }
.foot { text-align: center; padding-bottom: 8px; }
</style>
