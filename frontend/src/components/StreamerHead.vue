<script setup lang="ts">
// 受け取りページの見出しの配信者欄（#390）。設定の画面の見本も同じ部品。profile が無ければ名前の見出しだけ（今まで通り）
import Icon from './Icon.vue'
import type { DLProfile } from '../api/types.ts'
import { PROFILE_LINK_ICON, profileLinkKind, profileLinkLabel } from '../domain/profile.ts'
import { weekdayOf, WEEKDAYS } from '../domain/schedule.ts'

withDefaults(defineProps<{ name: string; profile?: DLProfile | null; /** 見本では見出しにしない */ heading?: string }>(), { heading: 'h1' })

// '12月10日木 21:00〜23:00'（API の ISO の日付と時差をそのまま見せる。曜日も ISO の日付から）
const nextWhen = (s: string, e: string) =>
  `${Number(s.slice(5, 7))}月${Number(s.slice(8, 10))}日${WEEKDAYS[weekdayOf(s.slice(0, 10))]} ${s.slice(11, 16)}〜${e.slice(11, 16)}`
</script>

<template>
  <component :is="heading" v-if="!profile" class="od-truncate">{{ name }}</component>
  <div v-else>
    <div class="shead">
      <div class="shead-top">
        <img v-if="profile.icon_url" class="shead-icon" :src="profile.icon_url" alt="" width="64" height="64" />
        <div class="shead-names">
          <component :is="heading" class="shead-name" :title="name">{{ name }}</component>
          <p v-if="profile.handle" class="shead-handle small muted">{{ profile.handle }}</p>
        </div>
      </div>
      <p v-if="profile.bio" class="shead-bio small">{{ profile.bio }}</p>
      <ul v-if="profile.links.length" class="shead-links">
        <li v-for="(l, i) in profile.links" :key="i">
          <a class="btn sm" :href="l.url" target="_blank" rel="noopener noreferrer"><Icon :name="PROFILE_LINK_ICON[profileLinkKind(l.url)]" size="sm" /><span class="shead-lbl">{{ profileLinkLabel(l.url) }}</span></a>
        </li>
      </ul>
      <p v-if="profile.next_stream" class="shead-next small">
        <Icon name="calendar" size="sm" />次の配信は {{ profile.next_stream.title }} {{ nextWhen(profile.next_stream.starts_at, profile.next_stream.ends_at) }}
      </p>
    </div>
  </div>
</template>

<style scoped>
.shead { display: grid; gap: var(--space-3); min-width: 0; }
.shead > * { min-width: 0; }
.shead-top { display: flex; align-items: center; gap: var(--space-3); }
.shead-icon { flex: none; width: 64px; height: 64px; object-fit: cover; border-radius: 50%; background: var(--color-muted); }
.shead-names { flex: 1 1 0; min-width: 0; }
.shead-name { margin: 0; font-size: var(--text-xl); font-weight: 700; line-height: 1.35; }
.shead-name, .shead-handle { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.shead-handle { margin: 0; }
.shead-bio { margin: 0; white-space: pre-line; overflow-wrap: anywhere; }
.shead-links { display: flex; flex-wrap: wrap; gap: var(--space-2); margin: 0; padding: 0; list-style: none; }
.shead-links li { min-width: 0; max-width: 100%; }
.shead-links .btn { max-width: 100%; min-height: 44px; }
.shead-lbl { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.shead-next { display: flex; align-items: center; gap: var(--space-1); margin: 0; overflow-wrap: anywhere; }
@media (orientation: landscape) and (max-height: 500px) {
  .shead { gap: var(--space-2); }
  .shead-icon { width: 44px; height: 44px; }
}
</style>
