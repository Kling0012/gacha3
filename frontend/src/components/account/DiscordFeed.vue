<script setup lang="ts">
// イベントの結果を流す Discord のチャンネル（2026-11-22 A-2）。Bot をつないだ配信者にだけ出す。既定はなし
import { computed, ref, watch } from 'vue'
import Icon from '../Icon.vue'
import DiscordMessage from './DiscordMessage.vue'
import { api, type DiscordChannel, type DiscordFeed, type DiscordGuild } from '../../api/index.ts'
import { visibleChannels } from '../../domain/discordVisible.ts'
import { toast } from '../../toast.ts'
import { errText } from './util.ts'

const props = defineProps<{ pid: number }>()
const guilds = ref<DiscordGuild[]>([])
const chans = ref(new Map<string, DiscordChannel[]>())
const feed = ref<DiscordFeed | null>(null)
const open = ref(false)
const busy = ref(false)
const error = ref('')
const sendLink = ref(true) // 文面の見本に受け取りリンクを出すか

watch(() => props.pid, async () => {
  guilds.value = []; feed.value = null; error.value = ''
  try {
    const s = await api.discordState()
    if (!s.enabled || !s.guilds?.length) return
    sendLink.value = s.send_link !== false
    const [f, ...cs] = await Promise.all([api.discordFeed(props.pid), ...s.guilds.map((g) => api.discordChannels(g.id).catch(() => null))])
    chans.value = new Map(s.guilds.map((g, i) => [g.id, visibleChannels(cs[i]?.channels ?? [], cs[i]?.visible_category_ids, f.channel_id)]))
    feed.value = f; guilds.value = s.guilds
    open.value = !!f.last_error // 送れなかったときは開いて理由を見せる
  } catch { guilds.value = [] }
}, { immediate: true })

const many = computed(() => guilds.value.length > 1)
// サーバー（2 つ以上のときだけ名前）とカテゴリごと
const groups = computed(() => guilds.value.flatMap((g) => {
  const m = new Map<string, DiscordChannel[]>()
  for (const c of chans.value.get(g.id) ?? []) m.set(c.category ?? 'カテゴリなし', [...(m.get(c.category ?? 'カテゴリなし') ?? []), c])
  return [...m.entries()].map(([cat, cs]) => ({ key: `${g.id}:${cat}`, label: many.value ? `${g.name ?? 'サーバー'} · ${cat}` : cat, gid: g.id, chans: cs }))
}))
const value = computed(() => (feed.value?.channel_id ? `${feed.value.guild_id}:${feed.value.channel_id}` : ''))
const current = computed(() => (feed.value?.channel_id ? chans.value.get(feed.value.guild_id ?? '')?.find((c) => c.id === feed.value!.channel_id) : undefined))

async function save(v: string) {
  const [gid, cid] = v ? v.split(':') : ['', '']
  error.value = ''; busy.value = true
  try {
    feed.value = await api.saveDiscordFeed(props.pid, cid ? { channel_id: cid, guild_id: gid } : { channel_id: null })
    toast(cid ? '結果を流すチャンネルを設定しました' : '結果を流すのをやめました')
  } catch (e) { error.value = errText(e, '保存できませんでした') } finally { busy.value = false }
}
</script>

<template>
  <template v-if="guilds.length && feed">
  <details class="fold" :open="open" @toggle="open = ($event.target as HTMLDetailsElement).open">
    <summary>Discord<span class="val">{{ feed.channel_id ? `#${current?.name ?? feed.channel_id}` : 'なし' }}</span></summary>
    <div class="body stack">
      <label class="field">結果を流すチャンネル
        <select :value="value" :disabled="busy" aria-describedby="df-err" @change="save(($event.target as HTMLSelectElement).value)">
          <option value="">なし</option>
          <optgroup v-for="g in groups" :key="g.key" :label="g.label">
            <option v-for="c in g.chans" :key="c.id" :value="`${g.gid}:${c.id}`">#{{ c.name }}</option>
          </optgroup>
        </select>
      </label>
      <p id="df-err" class="err" role="alert"><template v-if="error || feed.last_error"><Icon name="alert" size="sm" />{{ error || feed.last_error }}</template></p>
    </div>
  </details>
  <DiscordMessage :pid="pid" :send-link="sendLink" />
  </template>
</template>
