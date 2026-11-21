<script setup lang="ts">
const isMock = import.meta.env.VITE_API === 'mock'
import Icon from '../components/Icon.vue'
import { registrationOpen, sessionReady, user } from '../store/session.ts'
import { watch } from 'vue'
import { useRouter } from 'vue-router'
// ログイン済みの配信者は前回のプロジェクトのダッシュボードへ（設計案 2 章）
const lastProject = localStorage.getItem('gacha3-last-project')
const router = useRouter()
watch(sessionReady, (r) => { if (r && user.value && lastProject) router.replace(`/p/${lastProject}`) }, { immediate: true })
</script>

<template>
  <main id="main" class="page top" tabindex="-1">
    <div class="hero">
      <h1 class="brand"><svg class="mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="6" fill="var(--color-primary)" /><path d="M8 13h16v11H8zM6 9h20v4H6zM16 9v15" fill="none" stroke="var(--color-on-primary)" stroke-width="2.5" stroke-linejoin="round" /></svg><span translate="no">ガチャボックス</span></h1>

      <figure class="preview" aria-label="引いた結果の見本">
        <figcaption class="pv-head"><span>リスナーA</span><span class="muted num">11連 · 3,000pt</span></figcaption>
        <ul>
          <li class="pv-row"><span class="chip" style="--c:#d97706">SSR</span><span>ボイス「ただいま」</span><span class="badge accent">NEW</span></li>
          <li class="pv-row"><span class="chip" style="--c:#7c3aed">SR</span><span>ロック画面</span><span /></li>
          <li class="pv-row"><span class="chip" style="--c:#2563eb">R</span><span>壁紙 A</span><span class="muted num">×3</span></li>
          <li class="pv-row"><span class="chip" style="--c:#64748b">N</span><span>スタンプ</span><span class="muted num">×6</span></li>
        </ul>
      </figure>
    </div>

    <nav class="actions" aria-label="はじめかた" :aria-busy="!sessionReady" :class="{ wait: !sessionReady }">
      <RouterLink v-if="user" class="btn primary big" :to="lastProject ? `/p/${lastProject}` : '/p'">{{ user.username ?? user.email }} のガチャ<Icon name="chevron" /></RouterLink>
      <RouterLink v-else class="btn primary big" to="/local">登録なしで試す<Icon name="chevron" /></RouterLink>
      <div class="sub">
        <RouterLink v-if="registrationOpen && !user" class="btn quiet" to="/signup">アカウントを作る</RouterLink>
        <RouterLink v-if="!user" class="btn quiet" to="/login">ログイン</RouterLink>
        <RouterLink v-else class="btn quiet" to="/local">この端末のガチャ</RouterLink>
        <RouterLink v-if="isMock" class="btn quiet" to="/dl/demo">受け取りページの見本</RouterLink>
      </div>
      <p class="foot small"><RouterLink to="/projects">公開中のプロジェクト</RouterLink> ·
        <RouterLink to="/privacy">プライバシーポリシー</RouterLink></p>
    </nav>
  </main>
</template>

<style scoped>
.top { min-height: 100dvh; display: grid; grid-template-rows: 1fr auto; gap: var(--space-6); padding-top: max(var(--space-6), env(safe-area-inset-top)); }
.brand { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-3); overflow-wrap: anywhere; font-size: var(--text-2xl); letter-spacing: -.02em; }
.mark { width: 40px; height: 40px; flex: none; }
.hero { display: grid; align-content: center; gap: var(--space-8); }
.preview { margin: 0; padding: var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); display: grid; gap: var(--space-2); font-size: var(--text-sm); }
.pv-head { display: flex; justify-content: space-between; font-weight: 700; padding-bottom: var(--space-2); border-bottom: 1px solid var(--color-border); }
.preview ul { display: grid; gap: var(--space-2); }
.pv-row { display: grid; grid-template-columns: 56px 1fr auto; align-items: center; gap: var(--space-2); }
.actions { display: grid; gap: var(--space-2); padding-bottom: var(--space-2); }
.actions .big { justify-content: space-between; padding: 0 var(--space-6); }
.foot { text-align: center; }
.foot a { display: inline-flex; align-items: center; min-height: 44px; color: var(--color-muted-foreground); }
.sub { display: flex; flex-wrap: wrap; justify-content: center; gap: var(--space-2); }
.wait { visibility: hidden; }
</style>
