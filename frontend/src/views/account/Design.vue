<script setup lang="ts">
// デザイン（2026-11-24 段 9）: 受け取りページの色・フォント・背景。全体の既定とプロジェクトごと。
// PC は左に設定・右にプレビュー。300 円プランから（無料の人には案内とプランのボタン）。
import { computed, onMounted, ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import { api, ApiError, type Project } from '../../api/index.ts'
import { paid, type DesignImage, type ThemeState } from '../../api/paid.ts'
import { DEFAULT_TOKENS, FONTS, PRESETS, themeStyle, type ThemeTokens } from '../../domain/theme.ts'
import { toast } from '../../toast.ts'
import CardSettings from '../../components/account/CardSettings.vue'

const state = ref<ThemeState | null>(null)
const projects = ref<Project[]>([])
const images = ref<DesignImage[]>([])
const maxImages = ref(20)
const scope = ref<'default' | number>('default')
const t = ref<ThemeTokens>({ ...DEFAULT_TOKENS })
const busy = ref(false)
const err = ref('')
const file = ref<HTMLInputElement>()

const saved = computed(() => (scope.value === 'default' ? state.value?.default : state.value?.projects[String(scope.value)]) ?? null)
const bgUrl = computed(() => images.value.find((i) => i.id === t.value.bg_image_id)?.url ?? null)
const preview = computed(() => themeStyle({ tokens: t.value, bg_url: bgUrl.value }))
const COLORS: { key: 'accent' | 'background' | 'card' | 'text'; label: string }[] = [
  { key: 'accent', label: 'メインの色' }, { key: 'background', label: '背景の色' }, { key: 'card', label: 'カードの色' }, { key: 'text', label: '文字の色' },
]

onMounted(async () => {
  try {
    const [s, ps, im] = await Promise.all([paid.theme(), api.myProjects(), paid.designImages()])
    state.value = s; projects.value = ps; images.value = im.items; maxImages.value = im.max
    reset()
  } catch (e) { err.value = e instanceof ApiError ? e.message : '読み込めませんでした' }
})
function reset() { t.value = { ...DEFAULT_TOKENS, ...(saved.value ?? (scope.value !== 'default' ? state.value?.default : null) ?? {}) } }
watch(scope, reset)

async function save(clear = false) {
  busy.value = true
  try {
    state.value = await paid.saveTheme(clear ? null : t.value, scope.value === 'default' ? undefined : scope.value)
    toast(clear ? (scope.value === 'default' ? '標準のデザインに戻しました' : '全体の設定に戻しました') : '保存しました')
    if (clear) reset()
  } catch (e) { toast(e instanceof ApiError ? e.message : '保存できませんでした') } finally { busy.value = false }
}
async function upload(ev: Event) {
  const f = (ev.target as HTMLInputElement).files?.[0]
  if (!f) return
  busy.value = true
  try { const img = await paid.uploadDesignImage(f); images.value.push(img); t.value.bg_image_id = img.id; toast('画像をアップロードしました') }
  catch (e) { toast(e instanceof ApiError ? e.message : 'アップロードできませんでした') }
  finally { busy.value = false; if (file.value) file.value.value = '' }
}
async function removeImage(id: number) {
  if (!confirm('この画像を削除しますか')) return
  await paid.deleteDesignImage(id)
  images.value = images.value.filter((i) => i.id !== id)
  if (t.value.bg_image_id === id) t.value.bg_image_id = null
}
</script>

<template>
  <main id="main" class="page wide" tabindex="-1">
    <header class="bar"><h1>デザイン</h1></header>
    <p v-if="err" class="err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>
    <div v-else-if="state && !state.can_theme" class="empty">
      <Icon name="star" />
      <p>受け取りページのデザインは 300 円プランから設定できます</p>
      <RouterLink class="btn primary" to="/plan">プランを見る</RouterLink>
    </div>
    <div v-else-if="state" class="split">
      <form class="panel stack" @submit.prevent="save()">
        <label class="field">対象
          <select v-model="scope">
            <option value="default">すべてのプロジェクト</option>
            <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select>
        </label>
        <fieldset class="colors">
          <legend>色</legend>
          <label v-for="c in COLORS" :key="c.key" class="color"><input v-model="t[c.key]" type="color" />{{ c.label }}</label>
        </fieldset>
        <label class="field">フォント
          <select v-model="t.font"><option v-for="f in FONTS" :key="f.id" :value="f.id">{{ f.label }}</option></select>
        </label>
        <fieldset class="seg" aria-label="背景の模様">
          <label v-for="p in PRESETS" :key="p.id"><input v-model="t.preset" type="radio" name="preset" :value="p.id" />{{ p.label }}</label>
        </fieldset>
        <fieldset class="imgs">
          <legend>背景の画像 <span class="small muted num">{{ images.length }} / {{ maxImages }}</span></legend>
          <div class="thumbs">
            <label class="thumb none"><input v-model="t.bg_image_id" type="radio" name="bgimg" :value="null" />なし</label>
            <div v-for="i in images" :key="i.id" class="thumb-w">
              <label class="thumb" :style="{ backgroundImage: `url(${i.url})` }"><input v-model="t.bg_image_id" type="radio" name="bgimg" :value="i.id" /><span class="sr-only">画像 {{ i.id }}</span></label>
              <button class="btn icon quiet del" type="button" :aria-label="`画像 ${i.id} を削除`" @click="removeImage(i.id)"><Icon name="x" size="sm" /></button>
            </div>
          </div>
          <label class="btn up" :class="{ disabled: busy || images.length >= maxImages }"><Icon name="upload" size="sm" />画像をアップロード
            <input ref="file" class="sr-only" type="file" accept="image/png,image/jpeg,image/webp,image/gif" :disabled="busy || images.length >= maxImages" @change="upload" /></label>
        </fieldset>
        <div class="row end">
          <button v-if="saved" class="btn" type="button" :disabled="busy" @click="save(true)">{{ scope === 'default' ? '標準に戻す' : '全体の設定に戻す' }}</button>
          <button class="btn primary" type="submit" :disabled="busy">保存</button>
        </div>
      </form>
      <section class="preview" aria-label="プレビュー" :style="preview">
        <div class="pv-card">
          <p class="small pv-sub">配信者の名前</p>
          <h2 class="pv-title">景品の受け取り</h2>
          <ul class="pv-list"><li>限定ボイス</li><li>壁紙セット</li><li>サイン入りカード</li></ul>
          <span class="btn primary pv-btn">まとめて受け取る</span>
        </div>
      </section>
    </div>
    <CardSettings v-if="state" />
  </main>
</template>

<style scoped>
.split { display: grid; gap: var(--space-4); }
@media (min-width: 900px) { .split { grid-template-columns: minmax(320px, 2fr) 3fr; align-items: start; } .preview { position: sticky; top: 72px; } }
.panel { padding: var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
fieldset { border: 0; margin: 0; padding: 0; min-width: 0; }
legend { font-size: var(--text-sm); font-weight: 600; margin-bottom: var(--space-2); }
.colors { display: grid; grid-template-columns: repeat(2, 1fr); gap: var(--space-2); }
.color { display: flex; align-items: center; gap: var(--space-2); min-height: 44px; font-size: var(--text-sm); font-weight: 600; }
.color input { width: 44px; height: 36px; padding: 0; border: 1px solid var(--color-input); border-radius: var(--radius-sm); background: none; }
.thumbs { display: flex; flex-wrap: wrap; gap: var(--space-2); margin-bottom: var(--space-2); }
.thumb-w { position: relative; }
.thumb { position: relative; display: flex; align-items: center; justify-content: center; width: 72px; height: 54px; border: 2px solid var(--color-border); border-radius: var(--radius-md); background: center / cover no-repeat var(--color-muted); font-size: var(--text-xs); font-weight: 600; cursor: pointer; }
.thumb input { position: absolute; inset: 0; opacity: 0; margin: 0; cursor: pointer; }
.thumb:has(input:checked) { border-color: var(--color-primary); box-shadow: 0 0 0 2px var(--color-primary); }
.thumb:has(input:focus-visible) { outline: 3px solid var(--color-ring); outline-offset: 2px; }
.del { position: absolute; top: -10px; right: -10px; width: 28px; min-height: 28px; height: 28px; border-radius: 50%; background: var(--color-card); border: 1px solid var(--color-border); }
.up { position: relative; }
.up.disabled { opacity: 0.5; }
.end { justify-content: flex-end; }
.preview { min-height: 360px; padding: var(--space-6); border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-background); color: var(--color-foreground); display: grid; place-items: center; }
.pv-card { width: min(420px, 100%); color: var(--color-foreground); display: grid; gap: var(--space-2); padding: var(--space-5); background: var(--color-card); border-radius: var(--radius-lg); box-shadow: var(--shadow-sheet); }
.pv-title { font-size: var(--text-lg); color: inherit; }
.pv-sub { opacity: 0.75; }
.pv-list { margin: 0; padding-left: 1.2em; }
.pv-btn { justify-self: start; pointer-events: none; }
</style>
