<script setup lang="ts">
// 配信者欄（/settings/profile、#390）。何も設定しなければ受け取りページは今まで通り名前だけ。右（狭い画面は下）に見出しの見本
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import FormError from '../../components/FormError.vue'
import SettingsTabs from '../../components/SettingsTabs.vue'
import StreamerHead from '../../components/StreamerHead.vue'
import { useFormError } from '../../composables/formError.ts'
import { api, ApiError, type DLProfile, type FileItem, type Profile } from '../../api/index.ts'
import { user } from '../../store/session.ts'
import { toast } from '../../toast.ts'
import { ICON_MAX_BYTES, ICON_TYPES, isHttpUrl, isTooLongUrl } from '../../domain/profile.ts'
import { addDays, mondayOf } from '../../domain/schedule.ts'

const midnight = (date: string): string => {
  const [y, m, d] = date.split('-').map(Number)
  const off = -new Date(y, m - 1, d).getTimezoneOffset()
  const p2 = (n: number) => String(n).padStart(2, '0')
  return `${date}T00:00:00${off < 0 ? '-' : '+'}${p2(Math.floor(Math.abs(off) / 60))}:${p2(Math.abs(off) % 60)}`
}

const MAX_LINKS = 3
const handle = ref('')
const bio = ref('')
const showNext = ref(false)
const iconId = ref<number | null>(null)
const savedIcon = ref<number | null>(null)
const links = ref<string[]>([])
const images = ref<FileItem[]>([])
const iconSrc = ref<string | null>(null)
const busy = ref(false)
const uploading = ref(false)
const loading = ref(true)
const error = ref('')
const linkErr = useFormError()
watch(links, () => { if (linkErr.message.value) linkErr.clear() }, { deep: true })

function apply(p: Profile) {
  handle.value = p.handle ?? ''
  bio.value = p.bio ?? ''
  showNext.value = p.show_next
  iconId.value = savedIcon.value = p.icon_file_id
  links.value = p.links.map((l) => l.url)
}
onMounted(async () => {
  try {
    const [p, fs] = await Promise.all([
      api.profile(),
      // shortcut: 候補は新しい画像 200 件まで。足りない声が出たら検索の欄を足す
      api.listFiles(null, { file_type: 'file', media: 'image', page: 1, page_size: 200 }),
    ])
    images.value = fs.items.filter((f) => ICON_TYPES.includes(f.mime_type ?? '') && f.file_size <= ICON_MAX_BYTES)
    apply(p)
  } catch (e) { error.value = e instanceof ApiError ? e.message : '読み込めませんでした' } finally { loading.value = false }
})
// 保存してある画像が候補の外でも、選び直せるようにする
const unlisted = computed(() => savedIcon.value != null && !images.value.some((f) => f.id === savedIcon.value))

// 行の追加・削除でボタンや欄が消えるので、フォーカスを残る欄へ移す
const box = ref<HTMLElement>()
async function focusLink(i: number) {
  await nextTick()
  const inputs = box.value?.querySelectorAll('input') ?? []
  const to = inputs[Math.min(i, inputs.length - 1)] ?? box.value?.querySelector<HTMLElement>('.start')
  to?.focus()
}
function addLink() { links.value.push(''); void focusLink(links.value.length - 1) }
function removeLink(i: number) { links.value.splice(i, 1); void focusLink(i) }

function dropSrc() { if (iconSrc.value) URL.revokeObjectURL(iconSrc.value); iconSrc.value = null }
watch(iconId, async (id) => {
  dropSrc()
  if (id == null) return
  try {
    const blob = await api.fileContent(id)
    if (iconId.value === id) { dropSrc(); iconSrc.value = URL.createObjectURL(blob) }
  } catch { /* 見本に画像が出ないだけ。保存の時にサーバーが確かめる */ }
})
onBeforeUnmount(dropSrc)

const preview = ref<DLProfile | null>(null)
// 見本の「次の配信」は配信予定の公開の回のうち、終わりが今より後で一番早い物（サーバーの next_public_stream と同じ考え）
watch([handle, bio, iconSrc, links, showNext], async () => {
  const base = { handle: handle.value.trim() || null, bio: bio.value.trim() || null, icon_url: iconSrc.value,
    links: links.value.filter(isHttpUrl).map((url) => ({ url: url.trim() })) }
  const has = base.handle || base.bio || base.icon_url || base.links.length
  let next: DLProfile['next_stream']
  if (showNext.value && user.value) {
    try {
      const week = mondayOf(new Date())
      const occ = (await api.occurrences(midnight(addDays(week, -2)), midnight(addDays(week, 9))))
        .filter((o) => o.is_public && !o.skipped && Date.parse(o.ends_at) > Date.now())
        .sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at))[0]
      if (occ) next = { title: occ.title, starts_at: occ.starts_at, ends_at: occ.ends_at }
    } catch { /* 見本の次の配信が出ないだけ */ }
  }
  preview.value = has || next ? { ...base, next_stream: next ?? null } : null
}, { deep: true, immediate: true })

async function upload(e: Event) {
  const input = e.target as HTMLInputElement
  const f = input.files?.[0]
  input.value = ''
  if (!f) return
  if (!ICON_TYPES.includes(f.type) || f.size > ICON_MAX_BYTES) { toast('10MB までの PNG・JPEG・WebP・GIF の画像を選んでください'); return }
  uploading.value = true
  try {
    const file = await api.uploadFile(null, f)
    images.value = [file, ...images.value]
    iconId.value = file.id
    toast('画像を追加しました')
  } catch (err) { toast(err instanceof ApiError ? err.message : '画像を追加できませんでした') } finally { uploading.value = false }
}

async function save() {
  const urls = links.value.map((u) => u.trim()).filter(Boolean)
  const msg = !urls.every(isHttpUrl) ? 'リンクは http か https で始まる URL を入力してください' : urls.some(isTooLongUrl) ? 'リンクが長すぎます' : ''
  if (msg) {
    const bad = links.value
      .map((u, i) => (u.trim() && (!isHttpUrl(u) || isTooLongUrl(u)) ? `link-${i}` : null))
      .filter((k): k is string => k != null)
    linkErr.set(msg, bad)
    return
  }
  linkErr.clear()
  busy.value = true
  const typed = () => JSON.stringify([handle.value, bio.value, links.value, iconId.value, showNext.value])
  const sent = typed()
  try {
    const r = await api.saveProfile({ handle: handle.value.trim() || null, bio: bio.value.trim() || null, links: urls.map((url) => ({ url })), icon_file_id: iconId.value, show_next: showNext.value })
    // 待つ間に打ち足した物は、応答で上書きしない
    if (typed() === sent) apply(r)
    else savedIcon.value = r.icon_file_id
    toast('配信者欄を保存しました')
  } catch (e) { toast(e instanceof ApiError ? e.message : '保存できませんでした') } finally { busy.value = false }
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <SettingsTabs>
      <header class="ph">
        <div class="ph-t">
          <h1>配信者欄</h1>
          <p class="ph-lead">受け取りページの見出しに表示します。</p>
        </div>
      </header>
      <p v-if="loading" class="card card-b" aria-busy="true">読み込み中…</p>
      <p v-else-if="error" class="card card-b" role="alert">{{ error }}</p>
      <div v-else class="ac-design">
        <form class="card card-b stack acct-stack pf-form" novalidate @submit.prevent="save">
          <div class="field">
            <label for="pf-icon">アイコン</label>
            <select id="pf-icon" v-model="iconId">
              <option :value="null">設定しない</option>
              <option v-if="unlisted" :value="savedIcon">現在の画像</option>
              <option v-for="f in images" :key="f.id" :value="f.id">{{ f.original_name }}</option>
            </select>
            <label class="btn ac-up" :class="{ disabled: uploading }"><Icon name="upload" size="sm" />画像をアップロード
              <input class="sr-only" type="file" :accept="ICON_TYPES.join(',')" :disabled="uploading" @change="upload" /></label>
          </div>
          <label class="field">ID<input v-model="handle" maxlength="50" autocomplete="off" autocapitalize="off" spellcheck="false" /></label>
          <label class="field">ひとこと<textarea v-model="bio" maxlength="160" rows="3" /></label>
          <label class="ac-switch">
            <input type="checkbox" role="switch" v-model="showNext" />
            <span>次の配信を表示する<span class="small muted">配信予定の公開の回から自動で表示</span></span>
          </label>
          <fieldset ref="box" class="pf-links">
            <legend>リンク</legend>
            <div v-for="(_, i) in links" :key="i" class="pf-link">
              <input v-model="links[i]" type="url" maxlength="500" inputmode="url" placeholder="https://" :aria-label="`リンク ${i + 1}`" v-bind="linkErr.fieldAttrs(`link-${i}`)" />
              <button class="btn icon quiet" type="button" :aria-label="`リンク ${i + 1} を削除`" @click="removeLink(i)"><Icon name="trash" /></button>
            </div>
            <FormError :error-id="linkErr.errorId" :message="linkErr.message.value" />
            <button v-if="links.length < MAX_LINKS" class="btn start" type="button" @click="addLink"><Icon name="plus" size="sm" />リンクを追加</button>
          </fieldset>
          <button class="btn primary start" type="submit" :disabled="busy || uploading">保存</button>
        </form>
        <section class="ac-pv themed" aria-label="見本">
          <div class="ac-pv-card">
            <StreamerHead :name="user?.username ?? '配信者'" :profile="preview" heading="p" />
          </div>
        </section>
      </div>
    </SettingsTabs>
  </main>
</template>

<style scoped>
.pf-form { align-content: start; gap: var(--space-4); }
.pf-form .field select { width: 100%; }
.pf-form textarea { width: 100%; min-width: 0; padding: var(--space-2) var(--space-3); border: 1px solid var(--color-input); border-radius: var(--radius-md); background: var(--color-card); color: var(--color-foreground); font: inherit; font-size: var(--text-md); font-weight: 400; resize: vertical; }
.pf-form .ac-up { justify-self: start; }
.pf-links { display: grid; gap: var(--space-2); min-width: 0; margin: 0; padding: 0; border: 0; }
.pf-links legend { margin-bottom: var(--space-2); padding: 0; font-size: var(--text-sm); font-weight: 600; }
.pf-link { display: flex; align-items: center; gap: var(--space-2); }
.pf-link input { flex: 1 1 0; min-width: 0; }
.pf-link .btn { flex: none; }
</style>
