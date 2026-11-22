<script setup lang="ts">
// ホーム: 見せるページ（2026-11-22 利用者）。上から ひと言 → できること → 画面の見本 → もう一度はじめる。
// ログイン済みで前回のプロジェクトがある人は、今までどおりそのダッシュボードへ移す。設計案 2 章
import Icon from '../components/Icon.vue'
import FeatureList from '../components/guide/FeatureList.vue'
import ShotFigure from '../components/guide/ShotFigure.vue'
import { features, shots } from '../domain/guide.ts'
import { registrationOpen, sessionReady, user } from '../store/session.ts'
import { watch } from 'vue'
import { useRouter } from 'vue-router'
import { isSite } from '../site/flag.ts'
const isMock = import.meta.env.VITE_API === 'mock'
const lastProject = localStorage.getItem('gacha3-last-project')
const router = useRouter()
watch(sessionReady, (r) => { if (r && user.value && lastProject) router.replace(`/p/${lastProject}`) }, { immediate: true })
</script>

<template>
  <main id="main" class="page home" tabindex="-1">
    <header class="hero">
      <p class="brand"><svg class="mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="6" fill="var(--color-primary)" /><path d="M8 13h16v11H8zM6 9h20v4H6zM16 9v15" fill="none" stroke="var(--color-on-primary)" stroke-width="2.5" stroke-linejoin="round" /></svg><span translate="no">ガチャボックス</span></p>
      <h1>配信のガチャを作って抽選し、景品を受け取りリンクで渡せます。</h1>
      <div class="cta" :aria-busy="!sessionReady" :class="{ wait: !sessionReady }">
        <RouterLink v-if="isSite" class="btn primary big" to="/guide">使い方ガイド<Icon name="chevron" /></RouterLink>
        <template v-else>
        <RouterLink v-if="user" class="btn primary big" :to="lastProject ? `/p/${lastProject}` : '/p'">{{ user.username ?? user.email }} のガチャ<Icon name="chevron" /></RouterLink>
        <RouterLink v-else class="btn primary big" to="/local">登録なしで試す<Icon name="chevron" /></RouterLink>
        <RouterLink class="btn quiet" to="/guide">使い方ガイド</RouterLink>
        </template>
      </div>
    </header>

    <section class="block" aria-labelledby="h-feat">
      <h2 id="h-feat">できること</h2>
      <FeatureList :sections="features" />
    </section>

    <section class="block" aria-labelledby="h-shots">
      <h2 id="h-shots">画面</h2>
      <div class="shots">
        <ShotFigure v-for="s in shots" :key="s.key" :shot="s" />
      </div>
    </section>

    <!-- 見せる用の版 pon は裏にアプリが無いので、アプリへ入るボタンと規約などの道は出さない -->
    <section v-if="!isSite" class="block again" aria-labelledby="h-again">
      <h2 id="h-again">はじめる</h2>
      <div class="again-btns" :class="{ wait: !sessionReady }">
        <template v-if="user">
          <RouterLink class="btn primary big" :to="lastProject ? `/p/${lastProject}` : '/p'">{{ user.username ?? user.email }} のガチャ<Icon name="chevron" /></RouterLink>
          <RouterLink class="btn" to="/local">この端末のガチャ</RouterLink>
        </template>
        <template v-else>
          <RouterLink class="btn primary big" to="/local">登録なしで試す<Icon name="chevron" /></RouterLink>
          <RouterLink v-if="registrationOpen" class="btn" to="/signup">アカウントを作る</RouterLink>
          <RouterLink class="btn" to="/login">ログイン</RouterLink>
        </template>
        <RouterLink v-if="isMock" class="btn quiet" to="/dl/demo">受け取りページの見本</RouterLink>
      </div>
    </section>

    <footer class="foot small">
      <RouterLink to="/guide">使い方ガイド</RouterLink>
      <template v-if="!isSite">
        <RouterLink to="/projects">公開中のプロジェクト</RouterLink>
        <RouterLink to="/terms">利用規約</RouterLink>
        <RouterLink to="/privacy">プライバシーポリシー</RouterLink>
      </template>
    </footer>
  </main>
</template>

<style scoped>
.home { display: grid; gap: var(--space-12); padding-top: max(var(--space-8), env(safe-area-inset-top)); padding-bottom: var(--space-8); }
@media (min-width: 768px) { .home { max-width: 1040px; } }
.hero { display: grid; gap: var(--space-4); }
.brand { display: flex; align-items: center; gap: var(--space-3); font-weight: 700; font-size: var(--text-lg); }
.mark { width: 32px; height: 32px; flex: none; }
.hero h1 { font-size: var(--text-2xl); line-height: 1.4; letter-spacing: -.01em; text-wrap: balance; }
.cta { display: flex; flex-wrap: wrap; gap: var(--space-2); align-items: center; }
.big { justify-content: space-between; gap: var(--space-4); padding: 0 var(--space-6); }
@media (min-width: 768px) { .btn.big { width: auto; min-width: 280px; } }
.block { display: grid; gap: var(--space-4); }
.block h2 { font-size: var(--text-xl); }
.shots { display: grid; gap: var(--space-4); }
@media (min-width: 768px) { .shots { grid-template-columns: 1fr 1fr 0.42fr; align-items: start; } }
.again-btns { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.foot { display: flex; flex-wrap: wrap; gap: var(--space-1) var(--space-4); border-top: 1px solid var(--color-border); padding-top: var(--space-4); }
.foot a { display: inline-flex; align-items: center; min-height: 44px; color: var(--color-muted-foreground); }
.wait { visibility: hidden; }
</style>
