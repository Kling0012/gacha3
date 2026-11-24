<script setup lang="ts">
import { ref, watch } from 'vue'
import BackLink from '../components/BackLink.vue'
import Icon from '../components/Icon.vue'
import AccountMenu from '../components/AccountMenu.vue'
import { features } from '../store/features.ts'
import AdSlot from '../components/AdSlot.vue'
import { paid } from '../api/paid.ts'
import { themeStyle, type PageTheme } from '../domain/theme.ts'
import MergedPrizes from '../components/MergedPrizes.vue'
import { api, ApiError, type MyLink } from '../api/index.ts'
import { registrationOpen, sessionReady, user } from '../store/session.ts'
import { toast } from '../toast.ts'

const links = ref<MyLink[]>([])
const input = ref('')
const error = ref('')
const busy = ref(false)
const view = ref<'links' | 'all'>('links')

const loadErr = ref('')
watch(user, async (u) => {
  loadErr.value = ''
  try { links.value = u ? await api.myLinks() : [] } catch (e) { links.value = []; loadErr.value = e instanceof ApiError ? e.message : '読み込めませんでした' }
}, { immediate: true })

// 索引のデザイン（有料化、BILLING_ENABLED の設置だけ）: 登録した受け取りページのどれかに合わせる。選ばなければ標準
const indexLink = ref<number | null>(null)
const indexTheme = ref<PageTheme>(null)
watch(user, async (u) => {
  if (!u || !features.value.billing) return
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
    if (!links.value.some((l) => l.id === row.id)) links.value.unshift(row)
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
    await api.removeMyLink(l.id)
    links.value = links.value.filter((x) => x.id !== l.id)
    toast('外しました')
  } catch (e) { toast(e instanceof ApiError ? e.message : '外せませんでした') }
}
async function logout() {
  await api.logout()
  user.value = null
}
</script>

<template>
  <div class="themed" :style="themeStyle(indexTheme)">
  <main id="main" class="page has-nav" tabindex="-1">
    <header class="bar">
      <BackLink to="/" label="トップへ" />
      <h1>自分の景品</h1>
      <AccountMenu v-if="user && features.billing" />
      <button v-else-if="user" class="btn quiet" type="button" @click="logout">ログアウト</button>
    </header>

    <div v-if="!sessionReady" class="sk" style="height: 56px" aria-busy="true"><span class="sr-only">読み込み中</span></div>

    <div v-else-if="!user" class="empty">
      <Icon name="gift" />
      <div class="grid2 w">
        <RouterLink class="btn primary" :to="{ path: '/login', query: { next: '/me' } }">ログイン</RouterLink>
        <RouterLink v-if="registrationOpen" class="btn" :to="{ path: '/signup', query: { next: '/me' } }">アカウント作成</RouterLink>
      </div>
    </div>

    <template v-else>
      <form class="stack add" novalidate @submit.prevent="add">
        <label class="field" for="dl-link">受け取りリンク</label>
        <div class="row">
          <input id="dl-link" v-model="input" class="grow" type="url" inputmode="url" placeholder="https://…/s/…" autocomplete="off" spellcheck="false" :aria-invalid="!!error" aria-describedby="add-err" />
          <button class="btn primary" type="submit" :disabled="busy || !input.trim()"><Icon name="plus" size="sm" />追加</button>
        </div>
        <p id="add-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
        <p v-if="loadErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ loadErr }}</p>
      </form>

      <fieldset v-if="links.length > 1" class="seg tabs" aria-label="見かた">
        <label><input v-model="view" type="radio" name="me-view" value="links" />リンクごと</label>
        <label><input v-model="view" type="radio" name="me-view" value="all" />まとめて</label>
      </fieldset>
      <MergedPrizes v-if="view === 'all' && links.length > 1" :links="links" />
      <ul v-else-if="links.length" class="list">
        <li v-for="l in links" :key="l.id" class="mine">
          <a v-if="l.dl_url" class="item grow" :href="l.dl_url">
            <span class="grow"><span class="title">{{ l.streamer_name ?? '配信者' }}</span>
              <span class="sub num">{{ l.project_name }} · {{ l.target_name }} · {{ l.file_count }} 件</span></span>
            <Icon name="chevron" class="chev" />
          </a>
          <span v-else class="item grow muted"><span class="grow"><span class="title">{{ l.streamer_name ?? '配信者' }}</span>
            <span class="sub">{{ l.status === 'rotated' ? 'リンクが新しくなりました' : '終了しました' }}</span></span></span>
          <button class="btn icon quiet danger" type="button" :aria-label="`${l.streamer_name ?? '配信者'} の ${l.project_name} を外す`" @click="remove(l)"><Icon name="x" /></button>
        </li>
      </ul>
      <div v-else class="empty"><Icon name="inbox" /><p class="muted">まだありません</p></div>
      <label v-if="features.billing && links.length" class="field idx">デザイン
        <select :value="indexLink ?? ''" @change="pickIndex(($event.target as HTMLSelectElement).value)">
          <option value="">標準</option>
          <option v-for="l in links" :key="l.id" :value="l.id">{{ l.streamer_name ?? '配信者' }} · {{ l.project_name }}</option>
        </select>
      </label>
      <AdSlot v-if="features.billing" name="end" />
    </template>
  </main>
  </div>
</template>

<style scoped>
.add { gap: var(--space-1); }
.w { width: 100%; }
.mine { display: flex; align-items: center; padding-right: var(--space-1); }
.mine > .grow { flex: 1; min-width: 0; }
.list { margin-top: var(--space-4); }
.tabs { margin-top: var(--space-4); }
.idx { margin-top: var(--space-6); max-width: 360px; }
</style>
