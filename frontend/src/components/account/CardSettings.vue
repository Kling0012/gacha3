<script setup lang="ts">
// 結果のカードの設定（2026-11-24 段 8）。左に設定・右にプレビュー（見本の結果で描く）。
// 無料・300: テンプレート・縦横・品目が多い時の見せ方。500: ウォーターマークの変更・非表示、自分の画像、ハッシュタグ。
import { onMounted, ref, watch } from 'vue'
import Icon from '../Icon.vue'
import { ApiError } from '../../api/index.ts'
import { paid, type CardDesign, type DesignImage } from '../../api/paid.ts'
import { DENSE_LABEL, RATIO_LABEL, TEMPLATE_LABEL, drawCards } from '../../domain/card.ts'
import { cardOptions, loadPrefs, saveLocal } from '../../store/cardPrefs.ts'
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
  try { d.value = await paid.saveCardDesign(d.value); saveLocal(d.value); toast('保存しました') }
  catch (e) { toast(e instanceof ApiError ? e.message : '保存できませんでした') } finally { busy.value = false }
}
function toggleTag(t: string) {
  if (!d.value) return
  d.value.tags = d.value.tags.includes(t) ? d.value.tags.filter((x) => x !== t) : [...d.value.tags, t]
}
</script>

<template>
  <section v-if="d" class="split" aria-labelledby="h-card">
    <form class="panel stack" @submit.prevent="save">
      <h2 id="h-card">カード</h2>
      <fieldset class="seg" aria-label="テンプレート">
        <label v-for="(l, k) in TEMPLATE_LABEL" :key="k"><input v-model="d.template" type="radio" name="tpl" :value="k" />{{ l }}</label>
      </fieldset>
      <fieldset class="seg" aria-label="縦横">
        <label v-for="(l, k) in RATIO_LABEL" :key="k"><input v-model="d.ratio" type="radio" name="ratio" :value="k" />{{ l }}</label>
      </fieldset>
      <label class="field">景品が多い時
        <select v-model="d.dense"><option v-for="(l, k) in DENSE_LABEL" :key="k" :value="k">{{ l }}</option></select>
      </label>
      <label class="check-row"><input v-model="d.use_theme" type="checkbox" />受け取りページと同じ色</label>
      <template v-if="d.can_upload_design">
        <label class="check-row"><input v-model="d.watermark_show" type="checkbox" />ウォーターマークを表示</label>
        <label v-if="d.watermark_show" class="field">ウォーターマーク
          <input v-model="d.watermark_text" maxlength="40" placeholder="ガチャボックス" />
        </label>
        <label class="field">カードの画像
          <select v-model="d.image_id"><option :value="null">使用しない</option><option v-for="i in images" :key="i.id" :value="i.id">画像 {{ i.id }}</option></select>
        </label>
        <fieldset class="tags">
          <legend>ハッシュタグ</legend>
          <div class="row wrap">
            <button v-for="t in d.tag_presets" :key="t" class="btn tagbtn" type="button" :aria-pressed="d.tags.includes(t)" @click="toggleTag(t)">#{{ t }}</button>
          </div>
        </fieldset>
      </template>
      <p v-else class="small muted">X に投稿する時は #ガチャボックス が付きます。投稿画面で削除できます</p>
      <div class="row end"><button class="btn primary" type="submit" :disabled="busy">保存</button></div>
    </form>
    <div class="preview" aria-label="カードのプレビュー">
      <img v-for="(u, i) in preview" :key="u" :src="u" :alt="`カードのプレビュー ${i + 1}`" />
      <p v-if="!preview.length" class="small muted"><Icon name="image" size="sm" />作成中</p>
    </div>
  </section>
</template>

<style scoped>
.split { display: grid; gap: var(--space-4); margin-top: var(--space-6); }
@media (min-width: 900px) { .split { grid-template-columns: minmax(320px, 2fr) 3fr; align-items: start; } .preview { position: sticky; top: 72px; } }
.panel { padding: var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
.panel h2 { font-size: var(--text-md); }
fieldset { border: 0; margin: 0; padding: 0; min-width: 0; }
legend { font-size: var(--text-sm); font-weight: 600; margin-bottom: var(--space-2); }
.check-row { display: flex; align-items: center; gap: var(--space-2); min-height: 44px; font-size: var(--text-sm); font-weight: 600; }
.tagbtn[aria-pressed="true"] { background: var(--color-primary); border-color: var(--color-primary); color: var(--color-on-primary); }
.wrap { flex-wrap: wrap; }
.end { justify-content: flex-end; }
.preview { display: grid; gap: var(--space-3); }
.preview img { width: 100%; height: auto; border-radius: var(--radius-lg); border: 1px solid var(--color-border); }
</style>
