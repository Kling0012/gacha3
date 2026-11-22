<script setup lang="ts">
// サイト管理（super_admin だけ）: 数・ユーザー（作る・権限・停止・容量と期限・パスワード・削除）・招待・Discord の Bot。
import { computed, onMounted, ref } from 'vue'
import BackLink from '../../components/BackLink.vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import InviteManager from '../../components/account/InviteManager.vue'
import DiscordSecrets from '../../components/account/DiscordSecrets.vue'
import { api, type AdminStats, type AdminUser } from '../../api/index.ts'
import { user } from '../../store/session.ts'
import { toast } from '../../toast.ts'
import { errText, fmtBytes, num } from '../../components/account/util.ts'
import { usagePct } from '../../domain/listing.ts'

const stats = ref<AdminStats | null>(null)
const users = ref<AdminUser[] | null>(null)
const loadErr = ref<unknown>(null)
const q = ref('')
const openId = ref<number | null>(null)
const busy = ref(false)

const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  return (users.value ?? []).filter((u) => !s || u.email.toLowerCase().includes(s) || (u.username ?? '').toLowerCase().includes(s))
})

async function load() {
  try { [stats.value, users.value] = await Promise.all([api.adminStats(), api.adminUsers()]) } catch (e) { loadErr.value = e }
}
onMounted(load)

async function run(fn: () => Promise<unknown>, done: string) {
  busy.value = true
  try { await fn(); toast(done); await load() } catch (e) { toast(errText(e, 'できませんでした')) } finally { busy.value = false }
}

// 新しいユーザー
const adding = ref(false)
const nu = ref({ email: '', username: '', password: '' })
const addErr = ref('')
async function addUser() {
  addErr.value = ''
  if (!nu.value.email.trim() || nu.value.password.length < 8) { addErr.value = 'メールと 8 文字以上のパスワードを入れてください'; return }
  busy.value = true
  try {
    await api.adminCreateUser({ email: nu.value.email.trim(), password: nu.value.password, username: nu.value.username.trim() || undefined })
    nu.value = { email: '', username: '', password: '' }; adding.value = false; toast('作りました'); await load()
  } catch (e) { addErr.value = errText(e, '作れませんでした') } finally { busy.value = false }
}

// 1 人ぶんの編集（開いた行だけ）
const quotaMb = ref('')
const expiry = ref('')
const pw = ref('')
function toggle(u: AdminUser) {
  openId.value = openId.value === u.id ? null : u.id
  quotaMb.value = u.storage_quota_bytes == null ? '' : String(Math.round(u.storage_quota_bytes / 1024 / 1024))
  expiry.value = u.file_expiry_days == null ? '' : String(u.file_expiry_days)
  pw.value = ''
}
const isMe = (u: AdminUser) => u.id === user.value?.id
function saveStorage(u: AdminUser) {
  const mb = String(quotaMb.value).trim() === '' ? null : Math.max(0, Math.floor(Number(quotaMb.value)))
  const d = String(expiry.value).trim() === '' ? null : Math.max(1, Math.floor(Number(expiry.value)))
  if ((mb != null && !Number.isFinite(mb)) || (d != null && !Number.isFinite(d))) { toast('数で入れてください'); return }
  void run(() => api.adminSetStorage(u.id, { storage_quota_bytes: mb == null ? null : mb * 1024 * 1024, file_expiry_days: d }), '容量と期限を変えました')
}
function savePw(u: AdminUser) {
  if (pw.value.length < 8) { toast('8 文字以上にしてください'); return }
  void run(() => api.adminSetPassword(u.id, pw.value), 'パスワードを変えました')
}
function del(u: AdminUser) {
  if (!confirm(`${u.email} を消します。プロジェクトと景品も消えます。戻せません。`)) return
  void run(() => api.adminDeleteUser(u.id), '消しました').then(() => (openId.value = null))
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink to="/p" label="プロジェクトへ" />
      <h1>サイト管理</h1>
    </header>

    <LoadError v-if="loadErr" :error="loadErr" />
    <template v-else>
      <dl v-if="stats" class="stats num">
        <div><dt>ユーザー</dt><dd>{{ num(stats.users.total) }}</dd></div>
        <div><dt>有効</dt><dd>{{ num(stats.users.active) }}</dd></div>
        <div><dt>管理者</dt><dd>{{ num(stats.users.super_admins) }}</dd></div>
        <div><dt>プロジェクト</dt><dd>{{ num(stats.projects.total) }}</dd></div>
      </dl>

      <section class="section stack" aria-labelledby="u-h">
        <h2 id="u-h">ユーザー</h2>
        <label v-if="(users?.length ?? 0) > 8" class="field"><span class="sr-only">ユーザーを探す</span>
          <input v-model="q" type="search" placeholder="メール・名前で探す" autocomplete="off" />
        </label>
        <ul v-if="users" class="list">
          <li v-for="u in shown" :key="u.id">
            <button class="item" type="button" :aria-expanded="openId === u.id" :aria-controls="`u-${u.id}`" @click="toggle(u)">
              <span class="grow"><span class="title">{{ u.username ?? u.email }}</span>
                <span class="sub num">{{ u.email }}<template v-if="u.total_upload_bytes || u.storage_quota_bytes"> · {{ fmtBytes(u.total_upload_bytes ?? 0) }}<template v-if="u.storage_quota_bytes"> / {{ fmtBytes(u.storage_quota_bytes) }}</template></template></span>
                <meter v-if="usagePct(u.total_upload_bytes, u.storage_quota_bytes) != null" class="use" min="0" max="100" low="80" high="95" optimum="0" :value="usagePct(u.total_upload_bytes, u.storage_quota_bytes)!" :aria-label="`${u.username ?? u.email} の容量 ${usagePct(u.total_upload_bytes, u.storage_quota_bytes)}%`" /></span>
              <span v-if="u.site_role === 'super_admin'" class="badge">管理者</span>
              <span v-if="!u.is_active" class="badge">停止中</span>
              <Icon name="chevron" class="chev" :class="{ open: openId === u.id }" />
            </button>
            <div v-if="openId === u.id" :id="`u-${u.id}`" class="edit stack">
              <div class="grid2">
                <button class="btn" type="button" :disabled="busy || isMe(u)" @click="run(() => api.adminSetRole(u.id, u.site_role === 'super_admin' ? 'normal' : 'super_admin'), '権限を変えました')">
                  {{ u.site_role === 'super_admin' ? '管理者を外す' : '管理者にする' }}</button>
                <button class="btn" type="button" :disabled="busy || isMe(u)" @click="run(() => api.adminSetActive(u.id, !u.is_active), u.is_active ? '止めました' : '戻しました')">
                  {{ u.is_active ? '止める' : '戻す' }}</button>
              </div>
              <form class="grid2 end" novalidate @submit.prevent="saveStorage(u)">
                <label class="field">容量<span class="unit"><input v-model="quotaMb" type="number" min="0" inputmode="numeric" placeholder="無制限" /><span>MB</span></span></label>
                <label class="field">ファイルの期限<span class="unit"><input v-model="expiry" type="number" min="1" inputmode="numeric" placeholder="無期限" /><span>日</span></span></label>
                <button class="btn block span2" type="submit" :disabled="busy">容量と期限を保存</button>
              </form>
              <form class="row end" novalidate @submit.prevent="savePw(u)">
                <label class="field grow">新しいパスワード<input v-model="pw" type="password" autocomplete="new-password" minlength="8" /></label>
                <button class="btn" type="submit" :disabled="busy || pw.length < 8">変える</button>
              </form>
              <button class="btn quiet danger" type="button" :disabled="busy || isMe(u)" @click="del(u)"><Icon name="trash" size="sm" />このユーザーを消す</button>
            </div>
          </li>
        </ul>
        <form v-if="adding" class="stack" novalidate @submit.prevent="addUser">
          <label class="field">メールアドレス<input v-model="nu.email" type="email" autocomplete="off" /></label>
          <label class="field">名前<input v-model="nu.username" autocomplete="off" placeholder="なくてもよい" /></label>
          <label class="field">パスワード<input v-model="nu.password" type="password" autocomplete="new-password" :aria-invalid="!!addErr" aria-describedby="nu-err" /></label>
          <span id="nu-err" class="err" role="alert"><template v-if="addErr"><Icon name="alert" size="sm" />{{ addErr }}</template></span>
          <div class="grid2">
            <button class="btn quiet" type="button" @click="adding = false">やめる</button>
            <button class="btn primary" type="submit" :disabled="busy">作る</button>
          </div>
        </form>
        <button v-else class="btn quiet block" type="button" @click="adding = true"><Icon name="plus" size="sm" />ユーザーを作る</button>
      </section>

      <section class="section stack" aria-labelledby="i-h">
        <h2 id="i-h">招待</h2>
        <InviteManager admin />
      </section>

      <section class="section stack" aria-labelledby="d-h">
        <h2 id="d-h">Discord</h2>
        <DiscordSecrets />
      </section>
    </template>
  </main>
</template>

<style scoped>
.use { display: block; width: 100%; height: 6px; margin-top: 4px; }
.stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: var(--space-2); margin: 0 0 var(--space-4); }
.stats div { padding: var(--space-3); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
.stats dt { font-size: 12px; color: var(--color-muted-foreground); }
.stats dd { margin: 0; font-size: 20px; font-weight: 600; }
.list > li > button.item { width: 100%; text-align: left; background: none; border: 0; font: inherit; color: inherit; cursor: pointer; }
.chev.open { transform: rotate(90deg); }
.edit { padding: var(--space-3) var(--space-4) var(--space-4); }
.end { align-items: end; }
.span2 { grid-column: 1 / -1; }
.danger { color: var(--color-destructive); }
</style>
