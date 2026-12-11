<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import PubShell from '../components/PubShell.vue'
import Icon from '../components/Icon.vue'
import { features } from '../store/features.ts'
import AdSlot from '../components/AdSlot.vue'
import { paid } from '../api/paid.ts'
import { themeStyle, type PageTheme } from '../domain/theme.ts'
import MergedPrizes from '../components/MergedPrizes.vue'
import { api, ApiError, type MyLink } from '../api/index.ts'
import { registrationOpen, sessionReady, user } from '../store/session.ts'
import { toast } from '../toast.ts'
import { asMyLink, deviceOnly, listDeviceLinks, markDeviceLinkInvalid, removeDeviceLink, type DeviceLink } from '../domain/deviceLinks.ts'

const account = ref<MyLink[]>([])
// この端末で開いたリンク（#388）。アカウントに登録済みのトークンはアカウントの行を出す。サーバーへは送らない
const router = useRouter()
const device = ref<DeviceLink[]>([])
const deviceErr = ref('')
const deviceReady = ref(false)
async function loadDevice() {
  try { device.value = await listDeviceLinks() } catch { deviceErr.value = 'この端末の記録を読み込めませんでした' }
  deviceReady.value = true
}
void loadDevice()
const links = computed(() => [...account.value, ...deviceOnly(device.value, account.value).map((d, i) => asMyLink(d, i, router.resolve(`/dl/${encodeURIComponent(d.token)}`).href))])
async function invalid(token: string) {
  await markDeviceLinkInvalid(token, true)
  await loadDevice()
}
const input = ref('')
const error = ref('')
const busy = ref(false)
const view = ref<'links' | 'all'>('links')

const loadErr = ref('')
watch(user, async (u) => {
  loadErr.value = ''
  try { account.value = u ? await api.myLinks() : [] } catch (e) { account.value = []; loadErr.value = e instanceof ApiError ? e.message : '読み込めませんでした' }
}, { immediate: true })

// 索引のデザイン（有料化、BILLING_ENABLED の設置だけ）: 登録した受け取りページのどれかに合わせる。選ばなければ標準
const indexLink = ref<number | null>(null)
const indexTheme = ref<PageTheme>(null)
watch([user, () => features.value.billing], async ([u, billing]) => {
  if (!u || !billing) return
  try { const r = await paid.indexDesign(); indexLink.value = r.link_id; indexTheme.value = r.theme } catch { /* 標準のまま */ }
}, { immediate: true })
async function pickIndex(v: string) {
  try { const r = await paid.setIndexDesign(v ? Number(v) : null); indexLink.value = r.link_id; indexTheme.value = r.theme } catch { toast('変更できませんでした') }
}

async function add() {
  error.value = ''
  if (!input.value.trim()) return
  busy.value = true
  try {
    const row = await api.addMyLink(input.value)
    if (!account.value.some((l) => l.id === row.id)) account.value.unshift(row)
    input.value = ''
    toast('追加しました')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '追加できませんでした'
  } finally {
    busy.value = false
  }
}
async function remove(l: MyLink) {
  try {
    if (l.device) {
      await removeDeviceLink(l.device.token)
      await loadDevice()
      toast('この端末から削除しました')
    } else {
      await api.removeMyLink(l.id)
      // 端末の記録も削除する。残すと、同じイベントが端末の行としてすぐ戻る
      if (l.token) {
        try { await removeDeviceLink(l.token); await loadDevice() } catch { deviceErr.value = 'この端末の記録を削除できませんでした' }
      }
      account.value = account.value.filter((x) => x.id !== l.id)
      toast('外しました')
    }
  } catch (e) { toast(e instanceof ApiError ? e.message : l.device ? '削除できませんでした' : '外せませんでした') }
}

// 配信者ごとにまとめる（mock の meData）。並びは登録した順（新しい順）のまま
const q = ref('')
const cur = ref<string>('all')
const nameOf = (l: MyLink) => l.streamer_name ?? '配信者'
const hit = (l: MyLink, s: string) => !s || [nameOf(l), l.project_name, l.target_name].some((t) => t.toLowerCase().includes(s))
const streamers = computed(() => {
  const out: { name: string; links: MyLink[] }[] = []
  for (const l of links.value) {
    const x = out.find((y) => y.name === nameOf(l))
    if (x) x.links.push(l)
    else out.push({ name: nameOf(l), links: [l] })
  }
  return out
})
const curSt = computed(() => (cur.value === 'all' ? null : streamers.value.find((x) => x.name === cur.value) ?? null))
const shownSt = computed(() => {
  const s = q.value.trim().toLowerCase()
  return (curSt.value ? [curSt.value] : streamers.value).map((x) => ({ ...x, links: x.links.filter((l) => hit(l, s)) })).filter((x) => x.links.length)
})
const shownLinks = computed(() => shownSt.value.flatMap((x) => x.links))
const initial = (n: string) => [...n][0] ?? '?'
const pickOpen = ref(false)
function pick(name: string) { cur.value = name; pickOpen.value = false }
</script>

<template>
  <PubShell box class="themed" :style="themeStyle(indexTheme)">
    <header class="ph">
      <div class="ph-t">
        <RouterLink class="linkish up" to="/"><Icon name="back" size="sm" />トップへ</RouterLink>
        <h1>自分の景品</h1>
        <p class="ph-lead">{{ user ? '登録した受け取りリンクを、配信者ごと・イベントごとにまとめています。どの端末からでも同じ一覧です。' : links.length ? 'この端末で開いた受け取りリンクの一覧です。' : 'ログインすると、受け取りリンクを登録して後で一覧から開けます。' }}</p>
      </div>
    </header>

    <p v-if="deviceErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ deviceErr }}</p>

    <div v-if="!sessionReady || !deviceReady" class="sk me-sk" aria-busy="true"><span class="sr-only">読み込み中</span></div>

    <div v-else-if="!user && !links.length" class="card empty me-guest">
      <Icon name="gift" />
      <p class="row-title">ログインして景品をまとめる</p>
      <p class="small muted">配信者・イベントをまたいで、受け取りリンクを 1 つの一覧で確認できます。</p>
      <div class="od-cluster me-guest-b">
        <RouterLink class="btn primary" :to="{ path: '/login', query: { next: '/me' } }">ログイン</RouterLink>
        <RouterLink v-if="registrationOpen" class="btn" :to="{ path: '/signup', query: { next: '/me' } }">アカウント作成</RouterLink>
      </div>
    </div>

    <div v-else class="me2-grid">
      <aside class="me2-side">
        <section v-if="user" class="card" aria-labelledby="ma-h">
          <div class="card-h"><h2 id="ma-h">受け取りリンクを登録</h2></div>
          <form class="card-b me-add" novalidate @submit.prevent="add">
            <label class="field" for="dl-link">受け取りリンク</label>
            <div class="od-row">
              <input id="dl-link" v-model="input" class="od-fill" type="url" inputmode="url" placeholder="https://…/s/…" autocomplete="off" spellcheck="false" :aria-invalid="!!error" aria-describedby="add-hint add-err" />
              <button class="btn primary" type="submit" :disabled="busy || !input.trim()"><Icon name="plus" size="sm" />追加</button>
            </div>
            <p id="add-hint" class="small muted">配信者から届いた受け取りページのアドレスです。</p>
            <p id="add-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
          </form>
        </section>
        <section v-else class="card card-b me-login" aria-labelledby="ml-h">
          <h2 id="ml-h" class="row-title">ログインしてまとめて管理</h2>
          <div class="od-cluster">
            <RouterLink class="btn primary" :to="{ path: '/login', query: { next: '/me' } }">ログイン</RouterLink>
            <RouterLink v-if="registrationOpen" class="btn" :to="{ path: '/signup', query: { next: '/me' } }">アカウント作成</RouterLink>
          </div>
        </section>
        <section v-if="streamers.length" class="card me-side-card" aria-labelledby="mst-h">
          <div class="card-h"><h2 id="mst-h">配信者</h2><span class="small muted num">{{ streamers.length.toLocaleString('ja-JP') }} 人</span></div>
          <ul class="rows me-nav">
            <li><button type="button" class="row-link" :aria-current="cur === 'all' ? 'true' : undefined" @click="pick('all')"><span class="me-av sm me-av-all" aria-hidden="true"><Icon name="users" size="sm" /></span><span class="row-main"><span class="row-title od-truncate">すべての配信者</span><span class="row-sub num">配信者 {{ streamers.length.toLocaleString('ja-JP') }} 人</span></span></button></li>
            <li v-for="x in streamers" :key="x.name"><button type="button" class="row-link" :aria-current="cur === x.name ? 'true' : undefined" @click="pick(x.name)"><span class="me-av sm" aria-hidden="true">{{ initial(x.name) }}</span><span class="row-main"><span class="row-title od-truncate">{{ x.name }}</span><span class="row-sub num">イベント {{ x.links.length.toLocaleString('ja-JP') }}</span></span></button></li>
          </ul>
        </section>
        <section v-if="user && features.billing && account.length" class="card card-b">
          <label class="field">一覧のデザイン
            <select :value="indexLink ?? ''" @change="pickIndex(($event.target as HTMLSelectElement).value)">
              <option value="">標準</option>
              <option v-for="l in account" :key="l.id" :value="l.id">{{ nameOf(l) }} · {{ l.project_name }}</option>
            </select>
          </label>
        </section>
      </aside>

      <div class="me2-main">
        <details v-if="streamers.length" class="me-mpick" :open="pickOpen" @toggle="pickOpen = ($event.target as HTMLDetailsElement).open">
          <summary class="btn pick-btn"><span class="od-truncate">配信者: {{ curSt?.name ?? 'すべて' }}</span><span class="small muted num od-nowrap">{{ streamers.length.toLocaleString('ja-JP') }} 人</span><Icon name="chevron" size="sm" class="chev" /></summary>
          <div class="card me-mpick-b">
            <ul class="rows me-nav">
              <li><button type="button" class="row-link" :aria-current="cur === 'all' ? 'true' : undefined" @click="pick('all')"><span class="row-main"><span class="row-title od-truncate">すべての配信者</span></span></button></li>
              <li v-for="x in streamers" :key="x.name"><button type="button" class="row-link" :aria-current="cur === x.name ? 'true' : undefined" @click="pick(x.name)"><span class="me-av sm" aria-hidden="true">{{ initial(x.name) }}</span><span class="row-main"><span class="row-title od-truncate">{{ x.name }}</span><span class="row-sub num">イベント {{ x.links.length.toLocaleString('ja-JP') }}</span></span></button></li>
            </ul>
          </div>
        </details>

        <div v-if="links.length" class="me2-tools">
          <label class="field od-fill">検索
            <input v-model="q" type="search" placeholder="配信者・イベント・参加者の名前" autocomplete="off" enterkeyhint="search" />
          </label>
          <fieldset class="seg me-view">
            <legend class="sr-only">表示</legend>
            <label><input v-model="view" type="radio" name="me-view" value="links" />イベントごと</label>
            <label><input v-model="view" type="radio" name="me-view" value="all" />景品の一覧</label>
          </fieldset>
        </div>
        <p v-if="links.length" class="small muted num me2-sum">配信者 {{ streamers.length.toLocaleString('ja-JP') }} · イベント {{ links.length.toLocaleString('ja-JP') }}</p>
        <p v-if="loadErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ loadErr }}</p>

        <div v-if="curSt" class="me-cur od-row"><span class="small od-fill"><b>{{ curSt.name }}</b> さんのイベントだけを表示しています</span><button type="button" class="btn sm" @click="pick('all')">すべての配信者を表示</button></div>

        <div class="stack-md" aria-live="polite">
          <MergedPrizes v-if="view === 'all' && shownLinks.length" :links="shownLinks" filter @invalid="invalid" />
          <template v-else-if="shownSt.length">
            <section v-for="x in shownSt" :key="x.name" class="card me-st" :aria-label="x.name">
              <div class="card-h me-st-h"><span class="me-av sm" aria-hidden="true">{{ initial(x.name) }}</span><h2 class="od-truncate">{{ x.name }}</h2><span class="small muted num od-nowrap">イベント {{ x.links.length.toLocaleString('ja-JP') }}</span></div>
              <ul class="rows">
                <li v-for="l in x.links" :key="l.token ?? l.id" class="me-ev">
                  <a v-if="l.dl_url" class="row-link od-fill" :href="l.dl_url">
                    <span class="row-main"><span class="row-title od-truncate">{{ l.project_name }}</span>
                      <span class="row-sub num">{{ l.target_name }} さん<template v-if="l.file_count != null"> · {{ l.device ? '景品' : 'ファイル' }} {{ l.file_count.toLocaleString('ja-JP') }} 件</template><template v-if="user && l.device"> · この端末</template></span></span>
                    <Icon name="chevron" class="chev" />
                  </a>
                  <span v-else class="row-link od-fill muted"><span class="row-main"><span class="row-title od-truncate">{{ l.project_name }}</span>
                    <span class="row-sub">{{ l.device ? 'リンクが無効です' : l.status === 'rotated' ? 'リンクが新しくなりました' : '終了しました' }}</span></span></span>
                  <button class="btn icon quiet" type="button" :aria-label="`${nameOf(l)} の ${l.project_name} を${l.device ? 'この端末から削除' : '一覧から外す'}`" @click="remove(l)"><Icon name="x" /></button>
                </li>
              </ul>
            </section>
          </template>
          <div v-else-if="links.length" class="card empty"><Icon name="search" /><p class="row-title">「{{ q.trim() }}」に合うイベントはありません</p></div>
          <div v-else class="card empty"><Icon name="inbox" /><p class="row-title">まだ景品がありません</p><p class="small muted">受け取りページの「自分の景品に追加」か、受け取りリンクの登録から追加してください。</p></div>
        </div>
        <AdSlot v-if="features.billing" name="end" variant="banner" />
      </div>
    </div>
  </PubShell>
</template>
