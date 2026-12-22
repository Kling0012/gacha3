<script setup lang="ts">
// 受け取りページのデザイン（docs/design/mock の viewDesign）: 色・フォント・背景。全体の既定とイベントごと。
// 1024px 以上は左に設定・右にプレビュー。300 円プランから（無料の人には案内とプランのボタン）。下に結果のカードの設定。
import { computed, onMounted, ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import { api, ApiError, type Project } from '../../api/index.ts'
import { paid, type DesignImage, type ThemeState } from '../../api/paid.ts'
import { DEFAULT_TOKENS, FONTS, PRESETS, themeStyle, withoutBgImage, type ThemeTokens } from '../../domain/theme.ts'
import { toast } from '../../toast.ts'
import { useConfirm } from '../../composables/confirm.ts'
import CardSettings from '../../components/account/CardSettings.vue'

const { confirm } = useConfirm()
import SettingsTabs from '../../components/SettingsTabs.vue'
import { user } from '../../store/session.ts'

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
  if (!await confirm({
    title: 'この画像を削除しますか？',
    message: '背景に設定しているデザインからも外れます。この操作は取り消せません。',
    confirmLabel: '削除する',
    tone: 'danger',
  })) return
  // 消せなかった時は一覧と背景の指定をそのままにしてエラーを出す（#516）
  try { await paid.deleteDesignImage(id) } catch (e) { toast(e instanceof ApiError ? e.message : '削除できませんでした'); return }
  images.value = images.value.filter((i) => i.id !== id)
  // サーバーは保存してある配色からも外す（#499）。読み込んである配色からも外し、タブを移っても戻さない（#615）
  if (state.value) state.value = withoutBgImage(state.value, id)
  if (t.value.bg_image_id === id) t.value.bg_image_id = null
  toast('画像を削除しました')
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <SettingsTabs>
      <header class="ph">
        <div class="ph-t">
          <h1>受け取りページのデザイン</h1>
          <p class="ph-lead">参加者が開く受け取りページの見た目です。</p>
        </div>
      </header>
      <p v-if="err" class="err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>
      <div v-else-if="state" class="acct-stack">
        <section class="card" aria-labelledby="h-th">
          <div class="card-h">
            <h2 id="h-th">デザイン</h2>
            <span class="badge" :class="{ ok: state.can_theme }">{{ state.can_theme ? '利用可能' : '300 円プランから' }}</span>
          </div>
          <div v-if="!state.can_theme" class="card-b stack">
            <p class="small muted">受け取りページのデザインは 300 円プランから設定できます。</p>
            <RouterLink class="btn primary start" to="/plan">プランを見る</RouterLink>
          </div>
          <div v-else class="card-b ac-design">
            <form class="stack" @submit.prevent="save()">
              <label class="field">対象
                <select v-model="scope">
                  <option value="default">すべてのイベント</option>
                  <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
                </select>
              </label>
              <fieldset class="ac-colors">
                <legend>色</legend>
                <label v-for="c in COLORS" :key="c.key" class="ac-color"><input v-model="t[c.key]" type="color" />{{ c.label }}</label>
              </fieldset>
              <label class="field">フォント
                <select v-model="t.font"><option v-for="f in FONTS" :key="f.id" :value="f.id">{{ f.label }}</option></select>
              </label>
              <fieldset class="seg">
                <legend class="ac-lbl">背景の模様</legend>
                <label v-for="p in PRESETS" :key="p.id"><input v-model="t.preset" type="radio" name="preset" :value="p.id" />{{ p.label }}</label>
              </fieldset>
              <fieldset>
                <legend>背景の画像 <span class="small muted num">{{ images.length }} / {{ maxImages }}</span></legend>
                <div class="ac-thumbs">
                  <label class="ac-thumb"><input v-model="t.bg_image_id" type="radio" name="bgimg" :value="null" />なし</label>
                  <div v-for="i in images" :key="i.id" class="ac-thumb-w">
                    <label class="ac-thumb" :style="{ backgroundImage: `url(${i.url})` }"><input v-model="t.bg_image_id" type="radio" name="bgimg" :value="i.id" /><span class="sr-only">画像 {{ i.id }}</span></label>
                    <button class="btn icon quiet ac-thumb-del" type="button" :aria-label="`画像 ${i.id} を削除`" @click="removeImage(i.id)"><Icon name="x" size="sm" /></button>
                  </div>
                </div>
                <label class="btn ac-up" :class="{ disabled: busy || images.length >= maxImages }"><Icon name="upload" size="sm" />画像をアップロード
                  <input ref="file" class="sr-only" type="file" accept="image/png,image/jpeg,image/webp,image/gif" :disabled="busy || images.length >= maxImages" @change="upload" /></label>
              </fieldset>
              <div class="ac-acts">
                <button class="btn primary" type="submit" :disabled="busy">保存</button>
                <button v-if="saved" class="btn" type="button" :disabled="busy" @click="save(true)">{{ scope === 'default' ? '標準に戻す' : '全体の設定に戻す' }}</button>
              </div>
            </form>
            <section class="ac-pv" aria-label="プレビュー" :style="preview">
              <div class="ac-pv-card">
                <p class="small ac-pv-sub">{{ user?.username || '配信者の名前' }}</p>
                <p class="ac-pv-title">景品の受け取り</p>
                <ul class="ac-pv-list"><li>限定ボイス</li><li>壁紙セット</li><li>サイン入りカード</li></ul>
                <span class="btn primary block ac-pv-btn"><Icon name="download" size="sm" />まとめて受け取る</span>
              </div>
            </section>
          </div>
        </section>
        <CardSettings />
      </div>
    </SettingsTabs>
  </main>
</template>
