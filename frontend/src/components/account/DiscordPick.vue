<script setup lang="ts">
// リスナーの Discord の送り先（#114）: 付けない（既定）／既存から選ぶ／新しく作る。
// 作る場面（TargetsTab の追加・SetRun の新しいリスナー）とタブの行（既存のリスナー、current あり）で同じ物を使う。
// Bot をつないだ配信者だけに出す。既存から選ぶでまだ選んでいないときは { channel_id: '' } を返す（作る側で止める）。
import { computed, ref, watch } from 'vue'
import { api, type DiscordChannel, type DiscordForTarget, type DiscordGuild } from '../../api/index.ts'
import { errText } from './util.ts'
import { visibleChannels } from '../../domain/discordVisible.ts'

// compact: 1 行に畳む（回す画面、D16）。開くと今と同じ 3 択
// サーバーが 2 つ以上あれば、先にどのサーバーかを選ぶ（2026-11-22）。1 つなら今まで通り何も増えない
// currentGuild: 最初に選んでおくサーバー（プロジェクトが送るサーバー・一覧で選んだサーバー）。lockGuild: サーバーを選ばせない
const props = defineProps<{ canCreate: boolean; name: string; current?: string | null; currentGuild?: string | null; lockGuild?: boolean; compact?: boolean }>()
const model = defineModel<DiscordForTarget | null>({ default: null })
const uid = `dp${Math.random().toString(36).slice(2, 8)}`
const mode = ref<'none' | 'pick' | 'create'>(props.current ? 'pick' : 'none')
const picked = ref(props.current ?? '')
// 出るたびに今の値（作る場面なら「付けない」）から始める（#122: 前の選択が残らない）
model.value = props.current ? { channel_id: props.current } : null
const chans = ref<DiscordChannel[] | null>(null)
const visible = ref<string[] | null>(null)
const guilds = ref<DiscordGuild[]>([])
const gid = ref<string>(props.currentGuild ?? '')
api.discordState().then((s) => { guilds.value = s.guilds ?? []; if (!gid.value || !guilds.value.some((g) => g.id === gid.value)) gid.value = guilds.value[0]?.id ?? '' }).catch(() => {})
watch(() => props.currentGuild, (v) => { if (v) gid.value = v })
const many = computed(() => guilds.value.length > 1)
const createOk = computed(() => (many.value ? !!guilds.value.find((g) => g.id === gid.value)?.can_create : props.canCreate))
const withGuild = (v: DiscordForTarget): DiscordForTarget => (gid.value ? { ...v, guild_id: gid.value } : v)
// 畳んだときの 1 行（中の 3 択が model を変える）
const summary = computed(() => { const v = model.value; return v == null ? (props.current ? '外す' : 'なし') : 'create' in v ? '新しく作る' : '既存のチャンネル' })
const loadErr = ref('')
const q = ref('')

watch(model, (v) => { if (v == null) { mode.value = 'none'; picked.value = '' } })
watch(gid, (v, old) => { if (old && v !== old) { chans.value = null; picked.value = ''; if (mode.value === 'create' && !createOk.value) mode.value = 'none' } })
watch([mode, picked, gid], async ([m, c]) => {
  model.value = m === 'none' ? null : withGuild(m === 'create' ? { create: true } : { channel_id: c })
  if (m === 'pick' && chans.value == null) {
    loadErr.value = ''
    try { const r = await api.discordChannels(gid.value || undefined); visible.value = r.visible_category_ids ?? null; chans.value = r.channels } catch (e) { chans.value = []; loadErr.value = errText(e, 'チャンネルを読めませんでした') }
  }
}, { immediate: !!props.current })
// カテゴリごと（カテゴリ無しは最後）。名前・カテゴリ名の部分一致で絞る
const groups = computed(() => {
  const s = q.value.trim().toLowerCase()
  const m = new Map<string, { name: string; chans: DiscordChannel[] }>()
  for (const c of visibleChannels(chans.value ?? [], visible.value, props.current)) {
    if (s && !c.name.toLowerCase().includes(s) && !(c.category ?? '').toLowerCase().includes(s)) continue
    const k = c.parent_id ?? ''
    if (!m.has(k)) m.set(k, { name: c.category ?? 'カテゴリなし', chans: [] })
    m.get(k)!.chans.push(c)
  }
  return [...m.entries()].sort(([a], [b]) => (a === '' ? 1 : b === '' ? -1 : 0)).map(([, v]) => v)
})
</script>

<template>
  <details v-if="compact" class="dfold">
    <summary><span>Discord</span><span class="val">{{ summary }}</span></summary>
    <DiscordPick v-model="model" :can-create="canCreate" :name="name" :current="current" :current-guild="currentGuild" :lock-guild="lockGuild" />
  </details>
  <fieldset v-else class="dpick">
    <legend class="small">Discord の送り先</legend>
    <label v-if="many && !lockGuild && mode !== 'none'" class="field">サーバー
      <select v-model="gid"><option v-for="g in guilds" :key="g.id" :value="g.id">{{ g.name || g.id }}</option></select>
    </label>
    <div class="seg">
      <label><input v-model="mode" type="radio" :name="uid" value="none" />{{ current ? '外す' : 'なし' }}</label>
      <label><input v-model="mode" type="radio" :name="uid" value="pick" />既存から選ぶ</label>
      <label :class="{ off: !createOk }"><input v-model="mode" type="radio" :name="uid" value="create" :disabled="!createOk" />新しく作る</label>
    </div>
    <p v-if="current && mode === 'none'" class="small muted">送らなくなります。Discord のチャンネルは消しません</p>
    <p v-if="!createOk" class="small muted">新しく作るには、Discord のページでカテゴリを選んでください</p>
    <template v-if="mode === 'pick'">
      <p v-if="loadErr" class="err" role="alert">{{ loadErr }}</p>
      <p v-else-if="chans == null" class="small muted" aria-live="polite">読み込み中…</p>
      <template v-else>
        <label class="field">チャンネルを探す<input v-model="q" type="search" autocomplete="off" /></label>
        <div class="chans" role="radiogroup" :aria-label="`${name || 'メンバー'} の送り先チャンネル`">
          <template v-for="g in groups" :key="g.name">
            <p class="cat small muted" aria-hidden="true">{{ g.name }}</p>
            <label v-for="c in g.chans" :key="c.id" class="check ch"><input v-model="picked" type="radio" :name="`${uid}-ch`" :value="c.id" :aria-label="`#${c.name}（${g.name}）`" /><span class="grow">#{{ c.name }}</span></label>
          </template>
          <p v-if="current && chans.length && !chans.some((c) => c.id === current)" class="small err">今の送り先のチャンネルが見つかりません</p>
          <p v-if="!groups.length" class="small muted">見つかりません</p>
        </div>
      </template>
    </template>
    <p v-else-if="mode === 'create'" class="small muted">選んだカテゴリに「{{ name.trim() || 'メンバーの名前' }}」のプライベートチャンネルを作ります</p>
  </fieldset>
</template>

<style scoped>
.dpick { border: 0; padding: 0; margin: 0; display: grid; gap: var(--space-2); min-width: 0; }
.dpick legend { padding: 0; margin-bottom: var(--space-1); font-weight: 600; }
.off { opacity: .5; }
.dfold > summary { display: flex; gap: var(--space-2); align-items: center; min-height: 44px; cursor: pointer; font-size: var(--text-sm); font-weight: 600; }
.dfold > summary .val { color: var(--color-muted-foreground); font-weight: 400; }
.dfold[open] > summary { margin-bottom: var(--space-2); }
.chans { max-height: 240px; overflow-y: auto; border: 1px solid var(--color-border); border-radius: var(--radius-lg); padding: var(--space-1) var(--space-3); background: var(--color-card); }
.cat { margin: var(--space-2) 0 0; }
.ch { display: flex; gap: var(--space-3); align-items: center; min-height: 44px; }
.ch .grow { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
