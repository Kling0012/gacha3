<script setup lang="ts">
// 週間予定の画像（#392）。公開の予定だけから今週・来週を描いて保存する。選んだ形は覚える（store/cardPrefs.ts）。
// ロゴを消すのと背景の画像は 500 円のプランの人にだけ出す（受け取りページのデザインに上げた画像を使う）
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Icon from '../Icon.vue'
import { api, type Occurrence } from '../../api/index.ts'
import { paid, type CardDesign, type DesignImage } from '../../api/paid.ts'
import { RATIO_LABEL, shareCard } from '../../domain/card.ts'
import { mondayOf, queryRange, weekDates, weekLabel } from '../../domain/schedule.ts'
import { drawScheduleCard, scheduleCardOpts, scheduleRows } from '../../domain/scheduleCard.ts'
import { loadImage, loadPrefs, saveSchedulePrefs } from '../../store/cardPrefs.ts'
import { toast } from '../../toast.ts'
import { errText } from './util.ts'

/** version: 予定が変わるたびに増える（読み直す） */
const props = defineProps<{ version: number }>()
const now = new Date()
const week = ref(0)
const monday = computed(() => mondayOf(now, week.value))
const d = ref<CardDesign | null>(null)
const images = ref<DesignImage[]>([])
const data = ref<{ monday: string; occ: Occurrence[] } | null>(null)
const preview = ref<{ url: string; blob: Blob; name: string; alt: string } | null>(null)
const none = ref(false)
// 読めなかった時と描けなかった時は別に持つ（描き直しで読めなかった知らせが消えないように）
const readErr = ref('')
const drawErr = ref('')

onMounted(async () => {
  const p = await loadPrefs()
  if (p.can_upload_design) { try { images.value = (await paid.designImages()).items } catch (e) { toast(errText(e, '画像の一覧を読めませんでした')) } }
  d.value = p
})
let reading = 0
watch([monday, () => props.version], async () => {
  const n = ++reading, m = monday.value, { start, end } = queryRange(m)
  data.value = null; readErr.value = ''
  try { const occ = await api.occurrences(start, end); if (n === reading) data.value = { monday: m, occ } }
  catch (e) { if (n === reading) readErr.value = errText(e, '予定を読めませんでした') }
}, { immediate: true })

function clear() { if (preview.value) URL.revokeObjectURL(preview.value.url); preview.value = null }
onBeforeUnmount(() => { drawing++; clear() })
let drawing = 0
async function render() {
  const n = ++drawing, p = d.value, x = data.value
  drawErr.value = ''; none.value = false
  if (!p || !x) { clear(); return }
  const dates = new Set(weekDates(x.monday))
  const occ = x.occ.filter((o) => dates.has(o.date))
  const url = images.value.find((i) => i.id === p.sched_image_id)?.url ?? null
  const opts = scheduleCardOpts({ ...p, sched_image_url: url }, p.can_upload_design)
  const rows = scheduleRows(occ, opts.ratio)
  if (!rows.length) { clear(); none.value = true; return }
  try {
    const image = opts.imageUrl ? await loadImage(opts.imageUrl) : null
    // 選んである画像を出せない時は、黙って標準の背景にしない
    if (!image && p.can_upload_design && p.sched_image_id != null) throw new Error('背景の画像を読み込めませんでした')
    const blob = await drawScheduleCard(x.monday, occ, { ratio: opts.ratio, watermark: opts.watermark, image })
    if (n !== drawing) return
    clear()
    preview.value = { url: URL.createObjectURL(blob), blob, name: `配信予定-${x.monday}.png`,
      alt: `${weekLabel(x.monday, now)}の配信予定の画像、${rows.filter((r) => r.kind !== 'gap').map((r) => (r.time ? `${r.time} ${r.text}` : r.text)).join('、')}` }
  } catch (e) { if (n === drawing) { clear(); drawErr.value = e instanceof Error ? e.message : '画像を作れませんでした' } }
}
watch([data, d], render, { deep: true })

// 続けて選んでも順に保存する
let saving: Promise<unknown> = Promise.resolve()
function remember() {
  const p = { ...d.value! }
  saving = saving.then(() => saveSchedulePrefs(p)).catch((e) => toast(errText(e, '設定を保存できませんでした')))
}
async function save() {
  const p = preview.value
  if (!p) return
  if ((await shareCard(p.blob, p.name)) === 'saved') toast('画像を保存しました')
}
</script>

<template>
  <div v-if="d" class="ac-design">
    <form class="stack" @submit.prevent="save">
      <fieldset class="seg" aria-label="週">
        <label><input v-model="week" type="radio" name="si-week" :value="0" />今週</label>
        <label><input v-model="week" type="radio" name="si-week" :value="1" />来週</label>
      </fieldset>
      <fieldset class="seg" aria-label="縦横" @change="remember">
        <label v-for="(l, k) in RATIO_LABEL" :key="k"><input v-model="d.sched_ratio" type="radio" name="si-ratio" :value="k" />{{ l }}</label>
      </fieldset>
      <template v-if="d.can_upload_design">
        <label class="field">背景の画像
          <select v-model="d.sched_image_id" @change="remember"><option :value="null">使用しない</option><option v-for="i in images" :key="i.id" :value="i.id">画像 {{ i.id }}</option></select>
        </label>
        <RouterLink v-if="!images.length" class="linkish" to="/design">デザインで画像を追加</RouterLink>
        <label class="check si-logo"><input v-model="d.sched_watermark_show" type="checkbox" @change="remember" />ロゴを表示</label>
      </template>
      <button class="btn primary" type="submit" :disabled="!preview"><Icon name="download" size="sm" />保存</button>
    </form>
    <div class="ac-cards si-preview" aria-live="polite">
      <p v-if="readErr || drawErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ readErr || drawErr }}</p>
      <p v-else-if="none" class="small muted">この週の公開の予定はありません</p>
      <img v-else-if="preview" :src="preview.url" :alt="preview.alt" />
      <p v-else class="small muted"><Icon name="image" size="sm" />作成中</p>
    </div>
  </div>
</template>

<style scoped>
.si-logo { display: flex; align-items: center; gap: var(--space-2); min-height: 44px; font-weight: 600; }
.si-preview { align-content: start; }
/* 縦長の形でも画面の高さに収める */
.si-preview img { justify-self: center; width: auto; max-width: 100%; max-height: 70vh; }
</style>
