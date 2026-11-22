<script setup lang="ts">
// できること（ホーム）。配信者・参加者・Discord 対応の 3 組
import type { FeatureSection } from '../../domain/guide.ts'
defineProps<{ sections: FeatureSection[] }>()
</script>

<template>
  <div class="feat">
    <section v-for="s in sections" :key="s.id" class="fs" :class="s.id" :aria-labelledby="`f-${s.id}`">
      <h3 :id="`f-${s.id}`">{{ s.title }}</h3>
      <div class="groups">
        <div v-for="(g, i) in s.groups" :key="i" class="g">
          <h4 v-if="g.title">{{ g.title }}</h4>
          <ul><li v-for="it in g.items" :key="it">{{ it }}</li></ul>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.feat { display: grid; gap: var(--space-4); }
.fs { padding: var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); display: grid; gap: var(--space-3); }
.fs h3 { font-size: var(--text-lg); }
.groups { display: grid; gap: var(--space-4); }
@media (min-width: 768px) {
  .feat { grid-template-columns: 1fr 1fr; }
  .fs.streamer { grid-column: 1 / -1; }
  .streamer .groups { grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); }
}
.g { display: grid; gap: var(--space-1); align-content: start; }
.g h4 { font-size: var(--text-md); }
ul { display: grid; gap: 2px; padding-left: 1.2em; list-style: disc; color: var(--color-muted-foreground); font-size: var(--text-sm); }
</style>
