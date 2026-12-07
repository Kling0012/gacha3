<script setup lang="ts">
// 景品をメンバーごとに差し替えるファイル（#383）。確率に効かないので抽選済みのガチャでも変えられる。
// 景品の詳細を開くたびに作られるので、一覧はその時に 1 回読む（畳んだ見出しに件数を出す）
import { computed, nextTick, ref } from 'vue'
import Icon from '../Icon.vue'
import FilePicker from './FilePicker.vue'
import { api, type FileItem, type PrizeOverride, type Target } from '../../api/index.ts'
import { nameKey, searchNames } from '../../domain/names.ts'
import { toast } from '../../toast.ts'
import { errText, num } from './util.ts'

const props = defineProps<{ pid: number; sid: number; prizeId: number }>()
const rows = ref<PrizeOverride[]>([])
const members = ref<Target[] | null>(null)
const q = ref('')
const who = ref<Target | null>(null)
const busy = ref(false)
const head = ref<HTMLElement>()
const input = ref<HTMLInputElement>()
const back = ref<HTMLButtonElement>()
const hits = computed(() => searchNames(members.value ?? [], q.value).slice(0, 8))

async function load() {
  try { rows.value = await api.listPrizeOverrides(props.pid, props.sid, props.prizeId) } catch (e) { toast(errText(e, 'メンバーごとのファイルを読めませんでした')) }
}
void load()
// メンバーの一覧は開いた人だけが読む
async function onToggle(e: Event) {
  if (!(e.target as HTMLDetailsElement).open || members.value) return
  try { members.value = await api.listTargets(props.pid) } catch (err) { toast(errText(err, 'メンバーを読めませんでした')) }
}

// 押したボタンが消える時は、次に使う所へ焦点を移す（キーボードの位置を失わない）
async function choose(t: Target) { who.value = t; await nextTick(); back.value?.focus() }
async function reselect() { who.value = null; await nextTick(); input.value?.focus() }

async function assign(f: FileItem) {
  const t = who.value
  if (!t || busy.value) return
  busy.value = true
  try {
    await api.setPrizeOverride(props.pid, props.sid, props.prizeId, t.id, f.id)
    toast(`${t.name} さんに「${f.original_name}」を設定しました`)
    who.value = null; q.value = ''
    head.value?.focus()
    await load()
  } catch (e) { toast(errText(e, '設定できませんでした')) } finally { busy.value = false }
}
async function remove(r: PrizeOverride) {
  if (busy.value) return
  busy.value = true
  try {
    await api.removePrizeOverride(props.pid, props.sid, props.prizeId, r.id)
    toast(`${r.target_name} さんのファイルを削除しました`)
    head.value?.focus()
    await load()
  } catch (e) { toast(errText(e, '削除できませんでした')) } finally { busy.value = false }
}
</script>

<template>
  <details class="fold ge-ovr" @toggle="onToggle">
    <summary ref="head">メンバーごとのファイル<span class="val num">{{ rows.length ? `${num(rows.length)} 件` : '' }}</span></summary>
    <div class="body">
      <ul v-if="rows.length" class="list">
        <li v-for="r in rows" :key="r.id" class="item">
          <Icon :name="r.file_type === 'text' ? 'text' : 'file'" class="muted" />
          <span class="grow"><span class="title">{{ r.target_name }} さん</span><span class="sub">{{ r.file_name }}</span></span>
          <button class="btn icon quiet" type="button" :disabled="busy" :aria-label="`${r.target_name} さんのファイルを削除`" title="削除" @click="remove(r)"><Icon name="trash" /></button>
        </li>
      </ul>
      <template v-if="who">
        <div class="row">
          <span class="grow">{{ who.name }} さんのファイル</span>
          <button ref="back" class="btn quiet" type="button" @click="reselect">メンバーを選び直す</button>
        </div>
        <FilePicker :pid="pid" :label="`${who.name} さんのファイル`" @pick="assign" />
      </template>
      <template v-else>
        <label class="field">メンバーを検索<input ref="input" v-model="q" type="search" autocomplete="off" placeholder="名前を入力" /></label>
        <ul v-if="hits.length" class="pe-rows pe-box" aria-label="見つかったメンバー">
          <li v-for="t in hits" :key="t.id" class="pe-rowbtn">
            <button class="pe-link" type="button" @click="choose(t)"><span class="pe-main"><span class="pe-title">{{ t.name }} さん</span></span><Icon name="chevron" size="sm" /></button>
          </li>
        </ul>
        <p v-else-if="members && (!members.length || nameKey(q))" class="small muted">{{ members.length ? '見つかりません' : 'まだメンバーがいません' }}</p>
      </template>
    </div>
  </details>
</template>
