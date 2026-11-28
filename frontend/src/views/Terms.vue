<script setup lang="ts">
// 規約の全文（mock の viewDoc: 左に目次、右に本文）
import PubShell from '../components/PubShell.vue'
import { TERMS, TERMS_UPDATED } from '../domain/terms.ts'
import { jumpTo } from '../domain/jump.ts'
</script>

<template>
  <PubShell>
    <div class="doc-grid">
      <nav class="card doc-toc" aria-label="目次">
        <p class="doc-toc-h">目次</p>
        <ol><li v-for="(s, i) in TERMS" :key="s.h"><a :href="`#doc-${i}`" @click.prevent="jumpTo(`doc-${i}`)">{{ s.h }}</a></li></ol>
      </nav>
      <article class="doc">
        <h1>利用規約とプライバシーポリシー</h1>
        <p class="small muted">最終更新 {{ TERMS_UPDATED }}</p>
        <section v-for="(s, i) in TERMS" :key="s.h" class="doc-sec"><h2 :id="`doc-${i}`" tabindex="-1">{{ i + 1 }}. {{ s.h }}</h2><p v-for="(t, k) in s.p" :key="k">{{ t }}</p></section>
        <p class="doc-sec"><RouterLink to="/privacy">Google Drive へのバックアップの取り扱い</RouterLink></p>
      </article>
    </div>
  </PubShell>
</template>
