<script setup lang="ts">
import { ref, watch } from 'vue'
import BackLink from '../components/BackLink.vue'
import { api, ApiError, type MyLink } from '../api/index.ts'
import { user } from '../store/session.ts'
import { toast } from '../toast.ts'

const links = ref<MyLink[]>([])
const input = ref('')
const error = ref('')
const busy = ref(false)

watch(user, async (u) => { links.value = u ? await api.myLinks() : [] }, { immediate: true })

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
  await api.removeMyLink(l.id)
  links.value = links.value.filter((x) => x.id !== l.id)
  toast('外しました')
}
async function logout() {
  await api.logout()
  user.value = null
}
</script>

<template>
  <main class="page">
    <header class="bar">
      <BackLink to="/" label="トップへ" />
      <h1>自分の景品</h1>
      <button v-if="user" class="btn quiet" type="button" @click="logout">ログアウト</button>
    </header>

    <div v-if="!user" class="empty">
      <div class="grid2 w">
        <RouterLink class="btn primary" :to="{ path: '/login', query: { next: '/me' } }">ログイン</RouterLink>
        <RouterLink class="btn" :to="{ path: '/signup', query: { next: '/me' } }">アカウントを作る</RouterLink>
      </div>
    </div>

    <template v-else>
      <form class="row add" @submit.prevent="add">
        <label class="grow"><span class="sr-only">受け取りリンク</span>
          <input v-model="input" placeholder="受け取りリンクを貼る…" inputmode="url" autocomplete="off" spellcheck="false" :aria-invalid="!!error" aria-describedby="add-err" />
        </label>
        <button class="btn primary" type="submit" :disabled="busy || !input.trim()">追加</button>
      </form>
      <p id="add-err" class="err" role="alert">{{ error }}</p>

      <ul v-if="links.length" class="list">
        <li v-for="l in links" :key="l.id" class="mine">
          <a v-if="l.dl_url" class="item grow" :href="l.dl_url">
            <span class="grow"><span class="title">{{ l.streamer_name ?? '配信者' }}</span>
              <span class="sub num">{{ l.project_name }} · {{ l.target_name }} · {{ l.file_count }} 件</span></span>
          </a>
          <span v-else class="item grow muted"><span class="grow"><span class="title">{{ l.streamer_name ?? '配信者' }}</span>
            <span class="sub">{{ l.status === 'rotated' ? 'リンクが新しくなりました' : '終了しました' }}</span></span></span>
          <button class="btn quiet" type="button" :aria-label="`${l.streamer_name ?? '配信者'} の ${l.project_name} を外す`" @click="remove(l)">外す</button>
        </li>
      </ul>
      <p v-else class="empty muted">まだありません</p>
    </template>
  </main>
</template>

<style scoped>
.add { padding-top: 8px; }
.w { width: 100%; }
.mine { display: flex; align-items: center; padding-right: 8px; }
.mine > .grow { flex: 1; min-width: 0; }
.list { margin-top: 16px; }
.err:empty { display: none; }
</style>
