<script setup lang="ts">
// 結果のカードの設定（2026-11-24 段 8、受け取りページのデザインの下のカード）。左に設定・右にプレビュー（見本の結果で描く）。
// 無料・300: テンプレート・縦横・品目が多い時の見せ方。500: ウォーターマークの変更・非表示、自分の画像、ハッシュタグ。
import { onMounted, ref, watch } from 'vue'
import Icon from '../Icon.vue'
import PlanHint from '../PlanHint.vue'
import { cardHint } from '../../domain/planHint.ts'
import { features } from '../../store/features.ts'
import { ApiError } from '../../api/index.ts'
import { paid, type CardDesign, type DesignImage } from '../../api/paid.ts'
import { DENSE_LABEL, RATIO_LABEL, TEMPLATE_LABEL, drawCards } from '../../domain/card.ts'
import { cardOptions, loadPrefs, saveLocal } from '../../store/cardPrefs.ts'
import { withoutSchedule } from '../../domain/scheduleCard.ts'
import { toast } from '../../toast.ts'

const d = ref<CardDesign | null>(null)
const images = ref<DesignImage[]>([])
const preview = ref<string[]>([])
const busy = ref(false)
const SAMPLE = {
  gacha: '冬の景品ガチャ', listener: 'みかん', rolls: 100, pt: 10000, at: new Date().toISOString(),
  rows: [
    { name: '直筆サイン入りチェキ', tag: 'LR', color: '#db2777', n: 1 }, { name: 'ボイス「おやすみ」', tag: 'SSR', color: '#d97706', n: 3 },
    { name: '限定壁紙 冬', tag: 'SR', color: '#7c3aed', n: 12 }, { name: 'スタンプ詰め合わせ', tag: 'R', color: '#2563eb', n: 29 },
    { name: '待ち受け画像', tag: 'R', color: '#2563eb', n: 18 }, { name: 'アイコン枠', tag: 'N', color: '#0d9488', n: 9 },
    { name: 'メッセージカード', tag: 'N', color: '#0d9488', n: 7 }, { name: 'ハズレ', n: 21, lose: true },
  ],
}

onMounted(async () => {
  d.value = await loadPrefs()
  if (d.value.can_upload_design) { try { images.value = (await paid.designImages()).items } catch { /* なし */ } }
})
let timer: ReturnType<typeof setTimeout> | undefined
watch(d, () => { clearTimeout(timer); timer = setTimeout(render, 150) }, { deep: true })
async function render() {
  if (!d.value) return
  const blobs = await drawCards(SAMPLE, await cardOptions({ ...d.value, image_url: images.value.find((i) => i.id === d.value!.image_id)?.url ?? null }))
  preview.value.forEach((u) => URL.revokeObjectURL(u))
  preview.value = blobs.slice(0, 2).map((b) => URL.createObjectURL(b))
}
async function save() {
  if (!d.value) return
  busy.value = true
  // 週間予定の画像の設定（sched_*）はここでは変えないので送らない
  try { d.value = await paid.saveCardDesign(withoutSchedule(d.value)); saveLocal(d.value); toast('保存しました') }
  catch (e) { toast(e instanceof ApiError ? e.message : '保存できませんでした') } finally { busy.value = false }
}
function toggleTag(t: string) {
  if (!d.value) return
  d.value.tags = d.value.tags.includes(t) ? d.value.tags.filter((x) => x !== t) : [...d.value.tags, t]
}
</script>

<template>
  <section v-if="d" class="card" aria-labelledby="h-card">
    <div class="card-h"><h2 id="h-card">結果のカード</h2></div>
    <div class="card-b ac-design">
      <form class="stack" @submit.prevent="save">
        <fieldset class="seg">
          <legend class="ac-lbl">テンプレート</legend>
          <label v-for="(l, k) in TEMPLATE_LABEL" :key="k"><input v-model="d.template" type="radio" name="tpl" :value="k" />{{ l }}</label>
        </fieldset>
        <fieldset class="seg">
          <legend class="ac-lbl">縦横</legend>
          <label v-for="(l, k) in RATIO_LABEL" :key="k"><input v-model="d.ratio" type="radio" name="ratio" :value="k" />{{ l }}</label>
        </fieldset>
        <label class="field">景品が多い時
          <select v-model="d.dense"><option v-for="(l, k) in DENSE_LABEL" :key="k" :value="k">{{ l }}</option></select>
        </label>
        <label class="check"><input v-model="d.use_theme" type="checkbox" />受け取りページと同じ色</label>
        <template v-if="d.can_upload_design">
          <label class="check"><input v-model="d.watermark_show" type="checkbox" />ウォーターマークを表示</label>
          <label v-if="d.watermark_show" class="field">ウォーターマーク
            <input v-model="d.watermark_text" maxlength="40" placeholder="ガチャボックス" />
          </label>
          <label class="field">カードの画像
            <select v-model="d.image_id"><option :value="null">使用しない</option><option v-for="i in images" :key="i.id" :value="i.id">画像 {{ i.id }}</option></select>
          </label>
          <fieldset>
            <legend class="ac-lbl">ハッシュタグ</legend>
            <div class="ac-acts">
              <button v-for="t in d.tag_presets" :key="t" class="btn ac-tagbtn" type="button" :aria-pressed="d.tags.includes(t)" @click="toggleTag(t)">#{{ t }}</button>
            </div>
          </fieldset>
        </template>
        <p v-else class="small muted">X に投稿する時は #ガチャボックス が付きます。投稿画面で削除できます。</p>
        <div class="ac-acts"><button class="btn primary" type="submit" :disabled="busy">保存</button></div>
      </form>
      <div class="ac-cards" role="group" aria-label="カードのプレビュー">
        <PlanHint v-if="preview.length" kind="card" :text="cardHint(features.billing, d)" />
        <img v-for="(u, i) in preview" :key="u" :src="u" :alt="`カードのプレビュー ${i + 1}`" />
        <p v-if="!preview.length" class="small muted"><Icon name="image" size="sm" />作成中</p>
      </div>
    </div>
  </section>
</template>
