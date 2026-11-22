<script setup lang="ts">
import BackLink from '../components/BackLink.vue'
import { TERMS, TERMS_UPDATED } from '../domain/terms.ts'
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="bar"><BackLink to="/" label="トップへ" /><h1>利用規約とプライバシーポリシー</h1></header>
    <article class="doc">
      <p class="muted small">最終更新日: {{ TERMS_UPDATED }}</p>
      <section v-for="s in TERMS" :key="s.h"><h2>{{ s.h }}</h2><p v-for="(t, i) in s.p" :key="i">{{ t }}</p></section>
      <p><RouterLink to="/privacy">Google Drive へのバックアップの取り扱い</RouterLink></p>
    </article>
  </main>
</template>

<style scoped>
.doc { display: grid; gap: var(--space-6); max-width: 40em; line-height: 1.8; }
.doc section { display: grid; gap: var(--space-2); }
.doc h2 { font-size: var(--text-lg); }
</style>
