<script setup lang="ts">
// アイコンリングの試着（C-10）: 自分の画像を選んで丸く切り抜き、リングを重ねて見る・保存する。
// 自分の画像はブラウザの中だけで扱い、サーバーへ送らない。リングは受け取りの保存と同じ口で読む
import { onBeforeUnmount, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { useSheet } from '../composables/sheet.ts'
import { compose, POSE0, type Pose } from '../domain/ringtry.ts'
import { saveBlob } from '../domain/receive.ts'
import { toast } from '../toast.ts'

const SIZE = 512
const dlg = ref<HTMLDialogElement>()
const sh = useSheet(dlg)
const cv = ref<HTMLCanvasElement>()
const name = ref('')
const ring = ref<ImageBitmap | null>(null)
const me = ref<{ img: ImageBitmap; w: number; h: number } | null>(null)
const pose = ref<Pose>({ ...POSE0 })
const loading = ref(false)

function draw() {
  const ctx = cv.value?.getContext('2d')
  if (ctx) compose(ctx, SIZE, ring.value, me.value, pose.value)
}
watch([ring, me, pose], draw, { deep: true })

let seq = 0
async function open(prizeName: string, load: () => Promise<{ blob: Blob }>) {
  const n = ++seq
  name.value = prizeName; ring.value?.close(); ring.value = null; loading.value = true
  sh.open()
  try {
    const bmp = await createImageBitmap((await load()).blob)
    if (n === seq) ring.value = bmp
    else bmp.close()
  } catch { if (n === seq) toast('リングを読み込めませんでした') } finally { if (n === seq) loading.value = false }
}
defineExpose({ open })

async function pick(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  try {
    const img = await createImageBitmap(f)
    me.value?.img.close()
    me.value = { img, w: img.width, h: img.height }
    pose.value = { ...POSE0 }
  } catch { toast('画像を読み込めませんでした') }
}

// キャンバスを指でずらす（キーボードは下の横・縦で同じことができる）
let drag: { id: number; x: number; y: number; px: number; py: number } | null = null
function down(e: PointerEvent) {
  if (!me.value) return
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  drag = { id: e.pointerId, x: e.clientX, y: e.clientY, px: pose.value.x, py: pose.value.y }
}
function move(e: PointerEvent) {
  if (!drag || e.pointerId !== drag.id || !cv.value) return
  const w = cv.value.clientWidth
  pose.value = { ...pose.value, x: clamp(drag.px + (e.clientX - drag.x) / w), y: clamp(drag.py + (e.clientY - drag.y) / w) }
}
const up = () => { drag = null }
const clamp = (v: number) => Math.round(Math.min(0.5, Math.max(-0.5, v)) * 100) / 100

function save() {
  cv.value?.toBlob((b) => { if (b) saveBlob({ blob: b, filename: `試着_${name.value.replace(/\.[^.]+$/, '')}.png` }) }, 'image/png')
}
onBeforeUnmount(() => { ring.value?.close(); me.value?.img.close() })
</script>

<template>
  <dialog ref="dlg" class="sheet rt" aria-labelledby="rt-h" @cancel="sh.onCancel">
    <div class="sheet-grab" v-on="sh.grab"><span class="sheet-grip" aria-hidden="true" /><div class="sheet-head"><h2 id="rt-h" class="rt-h">{{ name }} を試着</h2><button class="btn icon quiet" type="button" aria-label="閉じる" @click="sh.close()"><Icon name="x" /></button></div></div>
    <canvas ref="cv" class="rt-cv" :class="{ movable: !!me }" :width="SIZE" :height="SIZE" role="img" :aria-label="`${name} を自分の画像に重ねた見本`" :aria-busy="loading" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up" />
    <label class="btn"><Icon name="image" size="sm" />{{ me ? '画像を変える' : '自分の画像を選ぶ' }}<input class="sr-only" type="file" accept="image/*" @change="pick" /></label>
    <template v-if="me">
      <label class="field">大きさ<input v-model.number="pose.scale" type="range" min="0.5" max="3" step="0.05" /></label>
      <label class="field">横<input v-model.number="pose.x" type="range" min="-0.5" max="0.5" step="0.01" /></label>
      <label class="field">縦<input v-model.number="pose.y" type="range" min="-0.5" max="0.5" step="0.01" /></label>
      <button class="btn primary" type="button" @click="save"><Icon name="download" size="sm" />保存</button>
    </template>
  </dialog>
</template>

<style scoped>
.rt-h { font-size: var(--text-md); min-width: 0; overflow-wrap: anywhere; }
.rt-cv { justify-self: center; width: min(100%, 320px); aspect-ratio: 1; border-radius: var(--radius-lg); background: var(--color-muted); touch-action: none; }
.rt-cv.movable { cursor: grab; }
.rt label.btn:focus-within { outline: 3px solid var(--color-ring); outline-offset: 2px; }
.rt input[type="range"] { min-height: var(--tap); padding: 0; border: 0; background: none; accent-color: var(--color-foreground); }
</style>
