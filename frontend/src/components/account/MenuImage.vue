<script setup lang="ts">
// お品書きの画像（B-5）。開いた人だけ景品の画像を読み、ブラウザの中で PNG・PSD を作る（サーバーは画像を作らない）
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import Icon from '../Icon.vue'
import { api, type FileItem, type GachaSet, type PrizeTag } from '../../api/index.ts'
import { drawMenu, menuOrder, menuPng, menuPsd, MENU_THEMES, type MenuItem, type MenuSort, type MenuTheme } from '../../domain/menu.ts'
import { saveBlob } from '../../domain/receive.ts'
import { toast } from '../../toast.ts'

const props = defineProps<{ g: GachaSet; tags: PrizeTag[]; files: Map<number, Pick<FileItem, 'id' | 'mime_type'>> }>()
const sort = ref<MenuSort>('asis')
const theme = ref<MenuTheme>('light')
const manual = ref<string[]>([])
const preview = ref<string | null>(null)
const busy = ref(false)

const base = computed<(MenuItem & { fid: number | null })[]>(() => {
  const tm = new Map(props.tags.map((t) => [t.id, t]))
  return props.g.prizes.filter((p) => !p.is_lose).map((p) => {
    const t = p.tag_id ? tm.get(p.tag_id) : undefined
    return { key: String(p.id), name: p.name, tag: t?.name ?? null, color: t?.color ?? null, rank: t?.sort_order ?? -1, fid: p.file_id }
  })
})
const ordered = computed(() => menuOrder(base.value, sort.value, manual.value))
watch(sort, (s) => { if (s === 'manual' && !manual.value.length) manual.value = base.value.map((x) => x.key) })
function move(i: number, d: number) {
  const k = ordered.value.map((x) => x.key)
  ;[k[i], k[i + d]] = [k[i + d], k[i]]
  manual.value = k
}

// 画像は 1 回だけ読む。画像でない・読めない物は頭文字で描く
const imgs = new Map<number, Promise<ImageBitmap | null>>()
function img(fid: number | null): Promise<ImageBitmap | null> {
  const f = fid ? props.files.get(fid) : undefined
  if (!f || !f.mime_type?.startsWith('image/')) return Promise.resolve(null)
  if (!imgs.has(f.id)) imgs.set(f.id, api.fileContent(f.id).then((b) => createImageBitmap(b)).catch(() => null))
  return imgs.get(f.id)!
}
async function build() {
  const list = ordered.value
  const bm = await Promise.all(list.map((x) => img(x.fid)))
  return drawMenu(props.g.name, list.map((x, i) => ({ ...x, img: bm[i] })), theme.value)
}

let seq = 0
async function render() {
  const n = ++seq
  try {
    const b = await menuPng(await build())
    if (n !== seq) return
    if (preview.value) URL.revokeObjectURL(preview.value)
    preview.value = URL.createObjectURL(b)
  } catch { if (n === seq) toast('画像を作れませんでした') }
}
const open = ref(false)
watch([open, ordered, theme], () => { if (open.value) void render() })
onBeforeUnmount(() => { if (preview.value) URL.revokeObjectURL(preview.value) })

async function save(kind: 'png' | 'psd') {
  if (busy.value) return
  busy.value = true
  try {
    const m = await build()
    saveBlob({ blob: kind === 'png' ? await menuPng(m) : menuPsd(m), filename: `${props.g.name}-お品書き.${kind}` })
  } catch { toast('画像を作れませんでした') } finally { busy.value = false }
}
</script>

<template>
  <details class="fold" @toggle="open = ($event.target as HTMLDetailsElement).open">
    <summary>お品書き<span class="val num">{{ base.length }} 種</span></summary>
    <div v-if="open" class="body stack">
      <fieldset class="seg">
        <legend class="sr-only">並び</legend>
        <label><input v-model="sort" type="radio" name="menu-sort" value="asis" />そのまま</label>
        <label><input v-model="sort" type="radio" name="menu-sort" value="rarity" />レア順</label>
        <label><input v-model="sort" type="radio" name="menu-sort" value="name" />名前順</label>
        <label><input v-model="sort" type="radio" name="menu-sort" value="manual" />手で</label>
      </fieldset>
      <ul v-if="sort === 'manual'" class="list" aria-label="並べ替え">
        <li v-for="(x, i) in ordered" :key="x.key" class="item">
          <span class="grow title">{{ x.name }}</span>
          <button class="btn icon quiet" type="button" :disabled="i === 0" :aria-label="`${x.name} を上へ`" @click="move(i, -1)"><Icon name="arrowUp" /></button>
          <button class="btn icon quiet" type="button" :disabled="i === ordered.length - 1" :aria-label="`${x.name} を下へ`" @click="move(i, 1)"><Icon name="arrowDown" /></button>
        </li>
      </ul>
      <fieldset class="seg">
        <legend class="sr-only">見た目</legend>
        <label v-for="(t, k) in MENU_THEMES" :key="k"><input v-model="theme" type="radio" name="menu-theme" :value="k" />{{ t.label }}</label>
      </fieldset>
      <img v-if="preview" class="menu-img" :src="preview" :alt="`${g.name} のお品書き`" />
      <div v-else class="sk menu-sk" aria-busy="true"><span class="sr-only">読み込み中</span></div>
      <div class="grid2">
        <button class="btn" type="button" :disabled="busy || !base.length" @click="save('png')"><Icon name="image" size="sm" />PNG を保存</button>
        <button class="btn" type="button" :disabled="busy || !base.length" @click="save('psd')"><Icon name="download" size="sm" />PSD を保存</button>
      </div>
    </div>
  </details>
</template>

<style scoped>
.menu-img { display: block; width: 100%; max-width: 480px; margin: 0 auto; height: auto; border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
.menu-sk { height: 240px; }
</style>
