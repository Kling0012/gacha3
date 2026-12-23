<script setup lang="ts">
// 運営のユーザー（super_admin だけ、docs/design/mock の viewAdminUsers）: 数・ユーザー（追加・権限・停止・容量と期限・パスワード・削除）。招待・Discord は別ページ。
import { computed, onMounted, ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import SettingsTabs from '../../components/SettingsTabs.vue'
import { api, type AdminGuestLink, type AdminGuestLinks, type AdminStats, type AdminUsage, type AdminUser } from '../../api/index.ts'
import { user } from '../../store/session.ts'
import { toast } from '../../toast.ts'
import { useConfirm } from '../../composables/confirm.ts'
import { errText, fmtBytes, num, timeText } from '../../components/account/util.ts'

const { confirm } = useConfirm()
import { usagePct } from '../../domain/listing.ts'
import { PLAN_QUOTA_BYTES, bytesLabel } from '../../domain/plan.ts'
import { USAGE_DAYS, periodOf } from '../../domain/siteUsage.ts'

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

// 利用状況（#379）: 期間を切り替えたら読み直す。後から返った古い期間の答えは捨てる
const days = ref<number>(30)
const usage = ref<AdminUsage | null>(null)
const usageErr = ref('')
let usageSeq = 0
async function loadUsage() {
  const n = ++usageSeq
  usageErr.value = ''
  try {
    const u = await api.adminUsage(periodOf(days.value))
    if (n === usageSeq) usage.value = u
  } catch (e) { if (n === usageSeq) usageErr.value = errText(e, '利用状況を読み込めませんでした') }
}
watch(days, loadUsage)
onMounted(loadUsage)

// ログインなしの預かり分（#417）: 新しい順に読み、さらに表示で次のページを続ける。停止した行はその場で期限切れにする
const guest = ref<AdminGuestLinks | null>(null)
const guestRows = ref<AdminGuestLink[]>([])
const guestErr = ref('')
async function loadGuest(next = false) {
  if (next) busy.value = true
  try {
    const g = await api.adminGuestLinks({ page: next && guest.value ? guest.value.page + 1 : 1 })
    const seen = new Set(next ? guestRows.value.map((l) => l.id) : [])  // 読む間に増えた分でずれた行は重ねない
    guestRows.value = [...(next ? guestRows.value : []), ...g.items.filter((l) => !seen.has(l.id))]
    guest.value = g
  } catch (e) {
    if (next) toast(errText(e, '読み込めませんでした')); else guestErr.value = errText(e, '読み込めませんでした')
  } finally { if (next) busy.value = false }
}
onMounted(() => loadGuest())
async function stopGuest(l: AdminGuestLink) {
  if (!await confirm({
    title: `リンク ${l.id} を停止しますか？`,
    message: '停止すると元に戻せません。',
    confirmLabel: '停止する',
    tone: 'danger',
  })) return
  busy.value = true
  try { Object.assign(l, await api.adminStopGuestLink(l.id)); toast('停止しました') } catch (e) { toast(errText(e, 'できませんでした')) } finally { busy.value = false }
}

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
    nu.value = { email: '', username: '', password: '' }; adding.value = false; toast('追加しました'); await load()
  } catch (e) { addErr.value = errText(e, '追加できませんでした') } finally { busy.value = false }
}

// 1 人ぶんの編集（開いた行だけ）
/** 一覧に出す上限: プランを含めた値（古い backend なら storage_quota_bytes） */
const quotaOf = (u: AdminUser) => u.storage_quota_bytes == null ? null : (u.quota_bytes ?? u.storage_quota_bytes)
const quotaMb = ref('')
const expiry = ref('')
const pw = ref('')
function toggle(u: AdminUser) {
  openId.value = openId.value === u.id ? null : u.id
  // 無料プランの合計より小さい値は効かない（容量はプランの合計との大きい方）ので、効いている値から始める
  quotaMb.value = u.storage_quota_bytes == null ? '' : String(Math.round(Math.max(u.storage_quota_bytes, PLAN_QUOTA_BYTES[0]) / 1024 / 1024))
  expiry.value = u.file_expiry_days == null ? '' : String(u.file_expiry_days)
  pw.value = ''
}
const isMe = (u: AdminUser) => u.id === user.value?.id
function saveStorage(u: AdminUser) {
  const mb = String(quotaMb.value).trim() === '' ? null : Math.max(0, Math.floor(Number(quotaMb.value)))
  const d = String(expiry.value).trim() === '' ? null : Math.max(1, Math.floor(Number(expiry.value)))
  if ((mb != null && !Number.isFinite(mb)) || (d != null && !Number.isFinite(d))) { toast('数で入れてください'); return }
  void run(() => api.adminSetStorage(u.id, { storage_quota_bytes: mb == null ? null : mb * 1024 * 1024, file_expiry_days: d }), '容量と期限を変更しました')
}
function savePw(u: AdminUser) {
  if (pw.value.length < 8) { toast('8 文字以上にしてください'); return }
  void run(() => api.adminSetPassword(u.id, pw.value), 'パスワードを変更しました')
}
async function del(u: AdminUser) {
  if (!await confirm({
    title: `${u.email} を削除しますか？`,
    message: 'イベントと景品も削除されます。この操作は取り消せません。',
    confirmLabel: '削除する',
    tone: 'danger',
  })) return
  void run(() => api.adminDeleteUser(u.id), '削除しました').then(() => (openId.value = null))
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <SettingsTabs>
      <header class="ph">
        <div class="ph-t">
          <h1>ユーザー</h1>
          <p v-if="stats" class="ph-lead num">{{ num(stats.users.total) }} 人 · 有効 {{ num(stats.users.active) }} 人 · 管理者 {{ num(stats.users.super_admins) }} 人 · イベント {{ num(stats.projects.total) }} 件</p>
        </div>
        <div class="ph-acts"><button class="btn primary" type="button" :aria-expanded="adding" @click="adding = !adding"><Icon name="plus" size="sm" />ユーザーを追加</button></div>
      </header>

      <LoadError v-if="loadErr" :error="loadErr" />
      <div v-else class="acct-stack">
        <section v-if="adding" id="nu-card" class="card" aria-labelledby="nu-h">
          <div class="card-h"><h2 id="nu-h">ユーザーを追加</h2></div>
          <form class="card-b stack" novalidate @submit.prevent="addUser">
            <label class="field">メールアドレス<input v-model="nu.email" type="email" autocomplete="off" /></label>
            <label class="field">名前<input v-model="nu.username" autocomplete="off" placeholder="なくてもよい" /></label>
            <label class="field">パスワード<input v-model="nu.password" type="password" autocomplete="new-password" :aria-invalid="!!addErr" aria-describedby="nu-err" /></label>
            <span id="nu-err" class="err" role="alert"><template v-if="addErr"><Icon name="alert" size="sm" />{{ addErr }}</template></span>
            <div class="ac-acts">
              <button class="btn primary" type="submit" :disabled="busy">追加</button>
              <button class="btn quiet" type="button" @click="adding = false">取り消し</button>
            </div>
          </form>
        </section>

        <section class="stack" aria-labelledby="us-h">
          <div class="ac-usage-h">
            <h2 id="us-h">利用状況</h2>
            <fieldset class="seg"><legend class="sr-only">期間</legend>
              <label v-for="d in USAGE_DAYS" :key="d"><input v-model.number="days" type="radio" name="us-days" :value="d" />{{ d }} 日</label>
            </fieldset>
          </div>
          <p v-if="usageErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ usageErr }}</p>
          <template v-else-if="usage">
            <div class="pe-stats">
              <div class="card pe-stat"><span class="pe-stat-l">引いた回数</span><span class="pe-stat-n">{{ num(usage.draws.draws) }}<small>回</small></span><span class="pe-stat-sub num">{{ num(usage.draws.rolls) }} 連</span></div>
              <div class="card pe-stat"><span class="pe-stat-l">容量の使用</span><span class="pe-stat-n">{{ fmtBytes(usage.storage.used_bytes) }}</span><span class="pe-stat-sub num">無料の枠を超えた人 {{ num(usage.storage.over_free) }} 人</span></div>
              <div class="card pe-stat"><span class="pe-stat-l">プランの表示</span><span class="pe-stat-n">{{ num(usage.plan.views) }}<small>回</small></span></div>
              <div class="card pe-stat"><span class="pe-stat-l">お申し込み</span><span class="pe-stat-n">{{ num(usage.plan.checkout_completed) }}<small>件</small></span><span class="pe-stat-sub num">開始 {{ num(usage.plan.checkout_started) }} 件</span></div>
            </div>
            <div class="card card-b stack">
              <h3 class="pe-stat-l">容量の上限に対する使用</h3>
              <dl class="ac-ratio num">
                <div><dt>50% 未満</dt><dd>{{ num(usage.storage.ratio.under_50) }} 人</dd></div>
                <div><dt>50〜80%</dt><dd>{{ num(usage.storage.ratio.under_80) }} 人</dd></div>
                <div><dt>80〜100%</dt><dd>{{ num(usage.storage.ratio.upto_100) }} 人</dd></div>
                <div><dt>100% 超</dt><dd>{{ num(usage.storage.ratio.over_100) }} 人</dd></div>
                <div><dt>上限なし</dt><dd>{{ num(usage.storage.unlimited) }} 人</dd></div>
              </dl>
            </div>
          </template>
          <p v-else class="small muted" aria-live="polite">読み込み中…</p>
        </section>

        <section class="stack" aria-labelledby="gl-h">
          <h2 id="gl-h">ログインなしの受け取りリンク</h2>
          <p v-if="guestErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ guestErr }}</p>
          <template v-else-if="guest">
            <div class="pe-stats two">
              <div class="card pe-stat"><span class="pe-stat-l">預かりの容量</span><span class="pe-stat-n">{{ fmtBytes(guest.total_bytes) }}</span></div>
              <div class="card pe-stat"><span class="pe-stat-l">リンク</span><span class="pe-stat-n">{{ num(guest.count) }}<small>件</small></span></div>
            </div>
            <div class="card">
              <ul v-if="guestRows.length" class="list" aria-label="ログインなしの受け取りリンクの一覧">
                <li v-for="l in guestRows" :key="l.id" class="item">
                  <span class="ac-kind" aria-hidden="true"><Icon name="link" size="sm" /></span>
                  <span class="grow"><span class="title num">リンク {{ l.id }}</span>
                    <span class="sub num">{{ timeText(l.created_at) }} 作成 · {{ fmtBytes(l.bytes) }}</span></span>
                  <span v-if="l.expired" class="badge bad">期限切れ</span>
                  <button v-else class="btn" type="button" :disabled="busy" :aria-label="`リンク ${l.id} を停止`" @click="stopGuest(l)">停止</button>
                </li>
              </ul>
              <p v-else class="card-b small muted">預かっているリンクはありません。</p>
              <div v-if="guestRows.length < guest.count" class="pe-more">
                <span class="small muted num" role="status">{{ num(guestRows.length) }} / {{ num(guest.count) }} 件</span>
                <button class="btn" type="button" :disabled="busy" @click="loadGuest(true)">さらに表示</button>
              </div>
            </div>
          </template>
          <p v-else class="small muted" aria-live="polite">読み込み中…</p>
        </section>

        <label class="field ac-search">ユーザーを検索
          <input v-model="q" type="search" placeholder="メール・名前で検索" autocomplete="off" />
        </label>
        <section class="card" aria-label="ユーザーの一覧">
          <ul v-if="users && shown.length" class="list">
            <li v-for="u in shown" :key="u.id">
              <button class="item" type="button" :aria-expanded="openId === u.id" :aria-controls="`u-${u.id}`" @click="toggle(u)">
                <span class="ac-kind" aria-hidden="true"><Icon name="user" size="sm" /></span>
                <span class="grow"><span class="title">{{ u.username ?? u.email }}</span>
                  <span class="sub num">{{ u.email }}<template v-if="u.total_upload_bytes || quotaOf(u)"> · {{ fmtBytes(u.total_upload_bytes ?? 0) }}<template v-if="quotaOf(u)"> / {{ bytesLabel(quotaOf(u)!) }}</template></template></span>
                  <meter v-if="usagePct(u.total_upload_bytes, quotaOf(u)) != null" class="ac-use" min="0" max="100" low="80" high="95" optimum="0" :value="usagePct(u.total_upload_bytes, quotaOf(u))!" :aria-label="`${u.username ?? u.email} の容量 ${usagePct(u.total_upload_bytes, quotaOf(u))}%`" /></span>
                <span v-if="u.site_role === 'super_admin'" class="badge hot">管理者</span>
                <span v-if="!u.is_active" class="badge bad">停止中</span>
                <Icon name="chevron" class="ac-chev" :class="{ open: openId === u.id }" />
              </button>
              <div v-if="openId === u.id" :id="`u-${u.id}`" class="ac-edit stack">
                <div class="ac-acts">
                  <button class="btn" type="button" :disabled="busy || isMe(u)" @click="run(() => api.adminSetRole(u.id, u.site_role === 'super_admin' ? 'normal' : 'super_admin'), '権限を変更しました')">
                    {{ u.site_role === 'super_admin' ? '管理者を解除' : '管理者に変更' }}</button>
                  <button class="btn" type="button" :disabled="busy || isMe(u)" @click="run(() => api.adminSetActive(u.id, !u.is_active), u.is_active ? '停止しました' : '再開しました')">
                    {{ u.is_active ? '利用を停止' : '利用を再開' }}</button>
                </div>
                <form class="grid2 ac-grid-end" novalidate @submit.prevent="saveStorage(u)">
                  <label class="field">容量<span class="unit"><input v-model="quotaMb" type="number" min="0" inputmode="numeric" placeholder="無制限" /><span>MB</span></span></label>
                  <label class="field">ファイルの期限<span class="unit"><input v-model="expiry" type="number" min="1" inputmode="numeric" placeholder="無期限" /><span>日</span></span></label>
                  <button class="btn start" type="submit" :disabled="busy">容量と期限を保存</button>
                </form>
                <form class="ac-acts" novalidate @submit.prevent="savePw(u)">
                  <label class="field grow">新しいパスワード<input v-model="pw" type="password" autocomplete="new-password" minlength="8" /></label>
                  <button class="btn" type="submit" :disabled="busy || pw.length < 8">変更</button>
                </form>
                <button class="btn danger start" type="button" :disabled="busy || isMe(u)" @click="del(u)"><Icon name="trash" size="sm" />このユーザーを削除</button>
              </div>
            </li>
          </ul>
          <div v-else-if="users" class="empty ac-empty"><Icon name="search" /><p class="small muted">「{{ q }}」に当てはまるユーザーはいません。</p></div>
          <p v-else class="card-b small muted" aria-live="polite">読み込み中…</p>
        </section>
      </div>
    </SettingsTabs>
  </main>
</template>
