<script setup lang="ts">
// 招待の発行・一覧・取り消し（運営の招待のページ）。admin なら権限（一般／サイト管理者）も選べる。
import { computed, onMounted, ref } from 'vue'
import Icon from '../Icon.vue'
import LoadError from './LoadError.vue'
import { api, type Invitation } from '../../api/index.ts'
import { copyText, toast } from '../../toast.ts'
import { errText, timeText } from './util.ts'

const props = defineProps<{ admin?: boolean }>()
const list = ref<Invitation[] | null>(null)
const loadErr = ref<unknown>(null)
const email = ref('')
const days = ref(7)
const role = ref<'normal' | 'super_admin'>('normal')
const busy = ref(false)
const error = ref('')
const made = ref<string | null>(null)

const open = computed(() => (list.value ?? []).filter((i) => !i.is_used && !i.is_expired))
const done = computed(() => (list.value ?? []).filter((i) => i.is_used || i.is_expired))

async function load() {
  try { list.value = props.admin ? await api.adminInvitations() : await api.myInvitations() } catch (e) { loadErr.value = e }
}
onMounted(load)

async function create() {
  error.value = ''
  const d = Math.floor(Number(days.value))
  if (!(d >= 1 && d <= 30)) { error.value = '有効期限は 1〜30 日です'; return }
  busy.value = true
  try {
    const body = { invite_email: email.value.trim() || null, expires_in_days: d }
    const r = props.admin ? await api.adminCreateInvitation({ ...body, site_role: role.value }) : await api.createInvitation(body)
    made.value = r.invite_url
    email.value = ''
    toast((await copyText(r.invite_url)) ? '招待リンクをコピーしました' : '招待リンクを作成しました')
    await load()
  } catch (e) { error.value = errText(e, '作成できませんでした') } finally { busy.value = false }
}
async function remove(i: Invitation) {
  try {
    if (props.admin) await api.adminDeleteInvitation(i.id); else await api.deleteInvitation(i.id)
    toast('取り消しました'); await load()
  } catch (e) { toast(errText(e, '取り消せませんでした')) }
}
const link = (i: Invitation) => `${location.origin}/invite?token=${encodeURIComponent(i.token)}`
async function copy(i: Invitation) { toast((await copyText(link(i))) ? 'コピーしました' : 'コピーできませんでした') }
</script>

<template>
  <LoadError v-if="loadErr" :error="loadErr" />
  <div v-else class="acct-stack">
    <section class="card" aria-labelledby="inv-new-h">
      <div class="card-h"><h2 id="inv-new-h">招待リンクを作成</h2></div>
      <form class="card-b stack" novalidate @submit.prevent="create">
        <label class="field">メールアドレス
          <input v-model="email" type="email" autocomplete="off" inputmode="email" placeholder="空なら誰でも使えるリンク" />
        </label>
        <div class="grid2">
          <label class="field">有効期限
            <span class="unit"><input v-model.number="days" type="number" min="1" max="30" inputmode="numeric" :aria-invalid="!!error" aria-describedby="inv-err" /><span>日</span></span>
          </label>
          <label v-if="admin" class="field">権限
            <select v-model="role"><option value="normal">一般</option><option value="super_admin">サイト管理者</option></select>
          </label>
        </div>
        <span id="inv-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></span>
        <button class="btn primary start" type="submit" :disabled="busy"><Icon name="link" size="sm" />招待リンクを作成</button>
        <p v-if="made" class="small muted ac-link"><a :href="made">{{ made }}</a></p>
      </form>
    </section>

    <section class="card" aria-labelledby="inv-open-h">
      <div class="card-h"><h2 id="inv-open-h">使える招待</h2><span class="small muted num">{{ open.length }} 件</span></div>
      <ul v-if="open.length" class="list">
        <li v-for="i in open" :key="i.id" class="item">
          <span class="ac-kind" aria-hidden="true"><Icon name="mail" size="sm" /></span>
          <span class="grow"><span class="title">{{ i.invite_email ?? '誰でも' }}<template v-if="i.site_role === 'super_admin'"> · 管理者</template></span>
            <span class="sub num">{{ timeText(i.expires_at) }} まで<template v-if="admin"> · {{ i.created_by_email }}</template></span></span>
          <button class="btn icon quiet" type="button" :aria-label="`${i.invite_email ?? '誰でも'} の招待リンクをコピー`" @click="copy(i)"><Icon name="copy" /></button>
          <button class="btn icon quiet" type="button" :aria-label="`${i.invite_email ?? '誰でも'} の招待を取り消す`" @click="remove(i)"><Icon name="trash" /></button>
        </li>
      </ul>
      <p v-else class="card-b small muted">使える招待はありません。</p>
    </section>
    <details v-if="done.length" class="fold ac-fold">
      <summary>使用済み・期限切れ {{ done.length }}</summary>
      <ul class="list">
        <li v-for="i in done" :key="i.id" class="item">
          <span class="grow"><span class="title">{{ i.invite_email ?? '誰でも' }}</span>
            <span class="sub">{{ i.is_used ? `${i.used_by_email ?? ''} が使用` : '期限切れ' }}</span></span>
        </li>
      </ul>
    </details>
  </div>
</template>
