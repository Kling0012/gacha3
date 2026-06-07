<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { adminApi } from '@/api/admin'
import { useToast } from '@/composables/useToast'
import AppLayout from '@/components/common/AppLayout.vue'
import type { User, Invitation, InvitationResponse } from '@/types'

const toast = useToast()

const router = useRouter()
const authStore = useAuthStore()

const users = ref<User[]>([])
const invitations = ref<Invitation[]>([])
const loading = ref(true)
const error = ref<string | null>(null)
const showCreateModal = ref(false)
const showPasswordModal = ref(false)
const showInviteModal = ref(false)
const showInviteUrlModal = ref(false)
const showStorageModal = ref(false)
const showDeleteConfirm = ref(false)
const deleteTarget = ref<User | null>(null)
const passwordTarget = ref<User | null>(null)
const storageTarget = ref<User | null>(null)
const newPassword = ref('')
const passwordError = ref('')
const activeTab = ref<'users' | 'invitations'>('users')

const storageForm = ref({
  quota_gb: '' as string | '',
  expiry_days: '' as string | '',
  reset_quota: false,
  reset_expiry: false,
})

const newUser = ref({
  email: '',
  password: '',
  username: '',
  site_role: 'normal'
})

const newInvite = ref({
  invite_email: '',
  site_role: 'normal',
  expires_in_days: 7
})

const createdInvite = ref<InvitationResponse | null>(null)

const isSuperAdmin = () => {
  return authStore.user?.site_role === 'super_admin'
}

async function fetchUsers() {
  loading.value = true
  error.value = null
  try {
    users.value = await adminApi.listUsers()
  } catch (e: any) {
    error.value = e.response?.data?.detail || 'ユーザーの取得に失敗しました'
  } finally {
    loading.value = false
  }
}

async function fetchInvitations() {
  try {
    invitations.value = await adminApi.listInvitations()
  } catch (e: any) {
    console.error('招待一覧の取得に失敗:', e)
  }
}

async function createUser() {
  if (!newUser.value.email || !newUser.value.password) {
    return
  }

  try {
    await adminApi.createUser(newUser.value)
    showCreateModal.value = false
    newUser.value = { email: '', password: '', username: '', site_role: 'normal' }
    await fetchUsers()
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'ユーザーの作成に失敗しました')
  }
}

async function toggleUserRole(user: User) {
  const newRole = user.site_role === 'super_admin' ? 'normal' : 'super_admin'
  if (!confirm(`${user.email}の権限を${newRole === 'super_admin' ? 'サイト管理者' : '通常ユーザー'}に変更しますか？`)) {
    return
  }

  try {
    await adminApi.updateUserRole(user.id, newRole)
    await fetchUsers()
  } catch (e: any) {
    toast.error(e.response?.data?.detail || '権限の変更に失敗しました')
  }
}

async function toggleUserActive(user: User) {
  if (user.id === authStore.user?.id) {
    toast.warning('自分自身のアカウントを無効化することはできません')
    return
  }

  const newStatus = !user.is_active
  if (!confirm(`${user.email}を${newStatus ? '有効化' : '無効化'}しますか？`)) {
    return
  }

  try {
    await adminApi.toggleUserActive(user.id, newStatus)
    await fetchUsers()
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'ステータスの変更に失敗しました')
  }
}

async function deleteUser(user: User) {
  if (user.id === authStore.user?.id) {
    toast.warning('自分自身のアカウントは削除できません')
    return
  }
  deleteTarget.value = user
  showDeleteConfirm.value = true
}

async function confirmDeleteUser() {
  if (!deleteTarget.value) return
  try {
    await adminApi.deleteUser(deleteTarget.value.id)
    toast.success('ユーザーを削除しました')
    showDeleteConfirm.value = false
    deleteTarget.value = null
    await fetchUsers()
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'ユーザーの削除に失敗しました')
  }
}

function openPasswordModal(user: User) {
  passwordTarget.value = user
  newPassword.value = ''
  passwordError.value = ''
  showPasswordModal.value = true
}

function openStorageModal(user: User) {
  storageTarget.value = user
  storageForm.value = {
    quota_gb: user.storage_quota_bytes != null
      ? String((user.storage_quota_bytes / (1024 ** 3)).toFixed(2))
      : '',
    expiry_days: user.file_expiry_days != null ? String(user.file_expiry_days) : '',
    reset_quota: false,
    reset_expiry: false,
  }
  showStorageModal.value = true
}

async function updateStorageSettings() {
  if (!storageTarget.value) return
  const payload: {
    storage_quota_bytes?: number | null
    file_expiry_days?: number | null
    reset_quota?: boolean
    reset_expiry?: boolean
  } = {}

  if (storageForm.value.reset_quota) {
    payload.reset_quota = true
  } else if (storageForm.value.quota_gb !== '') {
    const gb = parseFloat(storageForm.value.quota_gb)
    if (isNaN(gb) || gb < 0) {
      toast.warning('容量制限には0以上の数値を入力してください')
      return
    }
    payload.storage_quota_bytes = Math.round(gb * 1024 ** 3)
  }

  if (storageForm.value.reset_expiry) {
    payload.reset_expiry = true
  } else if (storageForm.value.expiry_days !== '') {
    const days = parseInt(storageForm.value.expiry_days)
    if (isNaN(days) || days < 1) {
      toast.warning('有効期限には1以上の整数を入力してください')
      return
    }
    payload.file_expiry_days = days
  }

  try {
    await adminApi.updateUserStorage(storageTarget.value.id, payload)
    showStorageModal.value = false
    await fetchUsers()
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'ストレージ設定の更新に失敗しました')
  }
}

function formatBytes(bytes: number | null): string {
  if (bytes === null || bytes === undefined) return '-'
  if (bytes === 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const k = 1024
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  const val = (bytes / Math.pow(k, i)).toFixed(i >= 2 ? 1 : 0)
  return `${val} ${units[i]}`
}

function storageUsagePercent(user: User): number {
  if (!user.storage_quota_bytes || !user.total_upload_bytes) return 0
  return Math.min(100, Math.round((user.total_upload_bytes / user.storage_quota_bytes) * 100))
}

async function changePassword() {
  if (!passwordTarget.value) return
  if (newPassword.value.length < 8) {
    passwordError.value = 'パスワードは8文字以上で入力してください'
    return
  }
  try {
    await adminApi.changePassword(passwordTarget.value.id, newPassword.value)
    showPasswordModal.value = false
    toast.success('パスワードを変更しました')
  } catch (e: any) {
    passwordError.value = e.response?.data?.detail || 'パスワードの変更に失敗しました'
  }
}

async function createInvitation() {
  try {
    createdInvite.value = await adminApi.createInvitation(newInvite.value)
    showInviteModal.value = false
    showInviteUrlModal.value = true
    newInvite.value = { invite_email: '', site_role: 'normal', expires_in_days: 7 }
    await fetchInvitations()
  } catch (e: any) {
    toast.error(e.response?.data?.detail || '招待URLの生成に失敗しました')
  }
}

async function deleteInvitation(invitationId: number) {
  if (!confirm('この招待URLを削除しますか？')) return
  
  try {
    await adminApi.deleteInvitation(invitationId)
    await fetchInvitations()
  } catch (e: any) {
    toast.error(e.response?.data?.detail || '招待の削除に失敗しました')
  }
}

function copyToClipboard(text: string) {
  navigator.clipboard.writeText(text).then(() => {
    toast.success('URLをクリップボードにコピーしました')
  }).catch(() => {
    toast.error('コピーに失敗しました')
  })
}

function copyInviteUrl(token: string) {
  const url = `${window.location.origin}/invite?token=${token}`
  copyToClipboard(url)
}

onMounted(async () => {
  if (!isSuperAdmin()) {
    router.push('/')
    return
  }
  await fetchUsers()
  await fetchInvitations()
})
</script>

<template>
  <AppLayout>
    <div class="max-w-7xl mx-auto">
    <div class="page-header">
      <div>
        <div class="flex items-center gap-4 mb-2">
          <router-link to="/my-projects" class="text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300 text-sm inline-flex items-center">
            <svg class="w-4 h-4 mr-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
            </svg>
            マイページ
          </router-link>
          <span class="text-slate-300">|</span>
          <router-link to="/site-admin" class="text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300 text-sm inline-flex items-center">
            <svg class="w-4 h-4 mr-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
            </svg>
            サイト管理
          </router-link>
        </div>
        <h1 class="page-title">ユーザー管理</h1>
      </div>
      <div class="flex gap-2">
        <button @click="showInviteModal = true" class="btn btn-primary">
          ✉️ 招待メールを送信
        </button>
        <button @click="showCreateModal = true" class="btn btn-secondary">
          + ユーザーを作成
        </button>
      </div>
    </div>

    <!-- Tabs -->
    <div class="mb-6 border-b border-slate-200 dark:border-slate-700">
      <nav class="flex gap-8">
        <button
          @click="activeTab = 'users'"
          :class="[
            'py-2 px-1 border-b-2 font-medium text-sm',
            activeTab === 'users'
              ? 'border-indigo-500 text-indigo-600 dark:text-indigo-400'
              : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300 dark:text-slate-400 dark:hover:text-slate-200 dark:hover:border-slate-600'
          ]"
        >
          ユーザー一覧 ({{ users.length }})
        </button>
        <button
          @click="activeTab = 'invitations'"
          :class="[
            'py-2 px-1 border-b-2 font-medium text-sm',
            activeTab === 'invitations'
              ? 'border-indigo-500 text-indigo-600 dark:text-indigo-400'
              : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300 dark:text-slate-400 dark:hover:text-slate-200 dark:hover:border-slate-600'
          ]"
        >
          招待URL一覧 ({{ invitations.length }})
        </button>
      </nav>
    </div>

    <div v-if="loading" class="card p-8 text-center">
      <div class="inline-block animate-spin rounded-full h-8 w-8 border-2 border-slate-300 border-t-indigo-600 dark:border-slate-600 dark:border-t-indigo-400"></div>
      <p class="mt-2 text-slate-600 dark:text-slate-400">読み込み中...</p>
    </div>

    <div v-else-if="error" class="rounded-xl border border-red-200 bg-red-50 p-4 dark:border-red-900/60 dark:bg-red-900/20">
      <p class="text-red-800 dark:text-red-200">{{ error }}</p>
    </div>

    <!-- Users Tab -->
    <div v-else-if="activeTab === 'users'" class="card overflow-x-auto">
      <table class="table">
        <thead class="bg-slate-50 dark:bg-slate-800/50">
          <tr>
            <th class="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              ユーザー
            </th>
            <th class="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              権限
            </th>
            <th class="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              ステータス
            </th>
            <th class="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              ストレージ使用量
            </th>
            <th class="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              登録日
            </th>
            <th class="px-6 py-3 text-right text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              操作
            </th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100 dark:divide-slate-700/50">
          <tr v-for="user in users" :key="user.id">
            <td class="px-6 py-4 whitespace-nowrap">
              <div class="text-sm font-medium text-slate-900 dark:text-slate-100">{{ user.email }}</div>
              <div v-if="user.username" class="text-sm text-slate-500 dark:text-slate-400">{{ user.username }}</div>
            </td>
            <td class="px-6 py-4 whitespace-nowrap">
              <span
                v-if="user.site_role === 'super_admin'"
                class="badge-primary"
              >
                サイト管理者
              </span>
              <span
                v-else
                class="badge-gray"
              >
                通常ユーザー
              </span>
            </td>
            <td class="px-6 py-4 whitespace-nowrap">
              <span
                v-if="user.is_active"
                class="badge-success"
              >
                有効
              </span>
              <span
                v-else
                class="badge-danger"
              >
                無効
              </span>
            </td>
            <!-- ストレージ列 -->
            <td class="px-6 py-4">
              <div class="text-sm text-slate-900 dark:text-slate-100">
                {{ formatBytes(user.total_upload_bytes) }}
                <span v-if="user.storage_quota_bytes" class="text-slate-400 dark:text-slate-500">
                  / {{ formatBytes(user.storage_quota_bytes) }}
                </span>
                <span v-else class="text-slate-400 dark:text-slate-500 text-xs">クォータ未設定</span>
              </div>
              <!-- progress bar -->
              <div v-if="user.storage_quota_bytes" class="mt-1 w-28 bg-slate-200 dark:bg-slate-700 rounded-full h-1.5">
                <div
                  class="h-1.5 rounded-full transition-all"
                  :class="storageUsagePercent(user) >= 90 ? 'bg-red-500' : storageUsagePercent(user) >= 70 ? 'bg-yellow-400' : 'bg-green-500'"
                  :style="{ width: storageUsagePercent(user) + '%' }"
                ></div>
              </div>
              <!-- expiry days -->
              <div class="text-xs text-slate-400 dark:text-slate-500 mt-0.5">
                <span v-if="user.file_expiry_days">有効期限: {{ user.file_expiry_days }}日</span>
                <span v-else>有効期限: 無期限</span>
              </div>
            </td>
            <td class="px-6 py-4 whitespace-nowrap text-sm text-slate-500 dark:text-slate-400">
              {{ new Date(user.created_at).toLocaleDateString('ja-JP') }}
            </td>
            <td class="px-6 py-4 whitespace-nowrap text-right text-sm font-medium">
              <button
                @click="openPasswordModal(user)"
                class="text-amber-600 hover:text-amber-700 dark:text-amber-400 dark:hover:text-amber-300 mr-3"
              >
                PW変更
              </button>
              <button
                @click="openStorageModal(user)"
                class="text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300 mr-3"
              >
                容量設定
              </button>
              <button
                @click="toggleUserRole(user)"
                class="text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300 mr-3"
              >
                権限変更
              </button>
              <button
                @click="toggleUserActive(user)"
                :class="user.is_active ? 'text-red-600 hover:text-red-700 dark:text-red-400 dark:hover:text-red-300' : 'text-emerald-600 hover:text-emerald-700 dark:text-emerald-400 dark:hover:text-emerald-300'"
                :disabled="user.id === authStore.user?.id"
                class="mr-3"
              >
                {{ user.is_active ? '無効化' : '有効化' }}
              </button>
              <button
                @click="deleteUser(user)"
                class="text-red-600 hover:text-red-700 dark:text-red-400 dark:hover:text-red-300"
                :disabled="user.id === authStore.user?.id"
              >
                削除
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Invitations Tab -->
    <div v-else-if="activeTab === 'invitations'" class="card overflow-x-auto">
      <div v-if="invitations.length === 0" class="p-8 text-center text-slate-500 dark:text-slate-400">
        招待URLはありません
      </div>
      <table v-else class="table">
        <thead class="bg-slate-50 dark:bg-slate-800/50">
          <tr>
            <th class="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              ステータス
            </th>
            <th class="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              権限
            </th>
            <th class="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              送信先メール
            </th>
            <th class="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              作成者
            </th>
            <th class="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              有効期限
            </th>
            <th class="px-6 py-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              使用者
            </th>
            <th class="px-6 py-3 text-right text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              操作
            </th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100 dark:divide-slate-700/50">
          <tr v-for="inv in invitations" :key="inv.id">
            <td class="px-6 py-4 whitespace-nowrap">
              <span
                v-if="inv.is_used"
                class="badge-success"
              >
                使用済み
              </span>
              <span
                v-else-if="inv.is_expired"
                class="badge-danger"
              >
                期限切れ
              </span>
              <span
                v-else
                class="badge-primary"
              >
                有効
              </span>
            </td>
            <td class="px-6 py-4 whitespace-nowrap text-sm text-slate-900 dark:text-slate-100">
              {{ inv.site_role === 'super_admin' ? 'サイト管理者' : '通常ユーザー' }}
            </td>
            <td class="px-6 py-4 whitespace-nowrap text-sm text-slate-900 dark:text-slate-100">
              {{ inv.invite_email || '-' }}
            </td>
            <td class="px-6 py-4 whitespace-nowrap text-sm text-slate-500 dark:text-slate-400">
              {{ inv.created_by_email }}
            </td>
            <td class="px-6 py-4 whitespace-nowrap text-sm text-slate-500 dark:text-slate-400">
              {{ new Date(inv.expires_at).toLocaleString('ja-JP') }}
            </td>
            <td class="px-6 py-4 whitespace-nowrap text-sm text-slate-500 dark:text-slate-400">
              {{ inv.used_by_email || '-' }}
            </td>
            <td class="px-6 py-4 whitespace-nowrap text-right text-sm font-medium">
              <button
                v-if="!inv.is_used && !inv.is_expired"
                @click="copyInviteUrl(inv.token)"
                class="text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300 mr-3"
              >
                URLコピー
              </button>
              <button
                v-if="!inv.is_used"
                @click="deleteInvitation(inv.id)"
                class="text-red-600 hover:text-red-700 dark:text-red-400 dark:hover:text-red-300"
              >
                削除
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Create User Modal -->
    <div v-if="showCreateModal" class="fixed inset-0 z-50 overflow-y-auto bg-slate-900/60 px-4 py-8 backdrop-blur-sm" @click.self="showCreateModal = false">
      <div class="mx-auto max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-lg dark:border-slate-700 dark:bg-slate-800">
        <div class="mt-3">
          <h3 class="text-lg font-medium leading-6 text-slate-900 dark:text-slate-100 mb-4">新規ユーザー作成</h3>
          <div class="space-y-4">
            <div>
              <label class="form-label">メールアドレス *</label>
              <input
                v-model="newUser.email"
                type="email"
                required
                class="mt-1 input w-full"
              />
            </div>
            <div>
              <label class="form-label">パスワード *</label>
              <input
                v-model="newUser.password"
                type="password"
                required
                class="mt-1 input w-full"
              />
            </div>
            <div>
              <label class="form-label">ユーザー名</label>
              <input
                v-model="newUser.username"
                type="text"
                class="mt-1 input w-full"
              />
            </div>
            <div>
              <label class="form-label">権限</label>
              <select v-model="newUser.site_role" class="mt-1 input w-full">
                <option value="normal">通常ユーザー</option>
                <option value="super_admin">サイト管理者</option>
              </select>
            </div>
          </div>
          <div class="flex gap-2 mt-6">
            <button @click="createUser" class="btn btn-primary flex-1">
              作成
            </button>
            <button @click="showCreateModal = false" class="btn btn-secondary flex-1">
              キャンセル
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Password Change Modal -->
    <div v-if="showPasswordModal" class="fixed inset-0 z-50 overflow-y-auto bg-slate-900/60 px-4 py-8 backdrop-blur-sm" @click.self="showPasswordModal = false">
      <div class="mx-auto max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-lg dark:border-slate-700 dark:bg-slate-800">
        <div class="mt-3">
          <h3 class="text-lg font-medium leading-6 text-slate-900 dark:text-slate-100 mb-1">パスワード変更</h3>
          <p class="text-sm text-slate-500 dark:text-slate-400 mb-4">{{ passwordTarget?.email }}</p>
          <div class="space-y-4">
            <div>
              <label class="form-label">新しいパスワード <span class="text-slate-400 dark:text-slate-500 text-xs">(最低8文字)</span></label>
              <input
                v-model="newPassword"
                type="password"
                class="mt-1 input w-full"
                placeholder="8文字以上"
                @keyup.enter="changePassword"
              />
            </div>
            <p v-if="passwordError" class="text-sm text-red-600">{{ passwordError }}</p>
          </div>
          <div class="flex gap-2 mt-6">
            <button @click="changePassword" class="btn btn-primary flex-1">変更</button>
            <button @click="showPasswordModal = false" class="btn btn-secondary flex-1">キャンセル</button>
          </div>
        </div>
      </div>
    </div>

    <!-- Storage Settings Modal -->
    <div v-if="showStorageModal" class="fixed inset-0 z-50 overflow-y-auto bg-slate-900/60 px-4 py-8 backdrop-blur-sm" @click.self="showStorageModal = false">
      <div class="mx-auto max-w-lg rounded-xl border border-slate-200 bg-white p-6 shadow-lg dark:border-slate-700 dark:bg-slate-800">
        <div class="mt-3">
          <h3 class="text-lg font-medium leading-6 text-slate-900 dark:text-slate-100 mb-1">ストレージ設定</h3>
          <p class="text-sm text-slate-500 dark:text-slate-400 mb-4">{{ storageTarget?.email }}</p>

          <!-- 現在の使用量 -->
          <div class="bg-slate-50 dark:bg-slate-700/50 rounded-lg p-3 mb-4 text-sm">
            <div class="flex justify-between">
              <span class="text-slate-600 dark:text-slate-400">現在の使用量</span>
              <span class="font-medium">{{ formatBytes(storageTarget?.total_upload_bytes ?? null) }}</span>
            </div>
            <div class="flex justify-between mt-1">
              <span class="text-slate-600 dark:text-slate-400">容量上限</span>
              <span class="font-medium">{{ storageTarget?.storage_quota_bytes ? formatBytes(storageTarget.storage_quota_bytes) : '無制限' }}</span>
            </div>
            <div class="flex justify-between mt-1">
              <span class="text-slate-600 dark:text-slate-400">ファイル有効期限</span>
              <span class="font-medium">{{ storageTarget?.file_expiry_days ? `${storageTarget.file_expiry_days}日` : '無期限' }}</span>
            </div>
          </div>

          <div class="space-y-5">
            <!-- アップロード容量制限 -->
            <div>
              <label class="form-label mb-1">
                アップロード容量制限 (GB)
                <span class="text-slate-400 dark:text-slate-500 text-xs ml-1">空欄 = 無制限</span>
              </label>
              <div class="flex gap-2 items-center">
                <input
                  v-model="storageForm.quota_gb"
                  type="number"
                  min="0"
                  step="0.1"
                  :disabled="storageForm.reset_quota"
                  class="input flex-1"
                  placeholder="例: 10 (10GB)"
                />
                <button
                  @click="storageForm.reset_quota = !storageForm.reset_quota; if(storageForm.reset_quota) storageForm.quota_gb = ''"
                  :class="storageForm.reset_quota ? 'btn btn-primary text-xs' : 'btn btn-secondary text-xs'"
                >
                  {{ storageForm.reset_quota ? '✓ 無制限にする' : '無制限にする' }}
                </button>
              </div>
              <p v-if="storageForm.quota_gb && !storageForm.reset_quota" class="text-xs text-slate-500 dark:text-slate-400 mt-1">
                = {{ formatBytes(Math.round(parseFloat(storageForm.quota_gb) * 1024 ** 3)) }}
              </p>
            </div>

            <!-- ファイル有効期限 -->
            <div>
              <label class="form-label mb-1">
                ファイル有効期限（日数）
                <span class="text-slate-400 dark:text-slate-500 text-xs ml-1">空欄 = 無期限</span>
              </label>
              <div class="flex gap-2 items-center">
                <input
                  v-model="storageForm.expiry_days"
                  type="number"
                  min="1"
                  :disabled="storageForm.reset_expiry"
                  class="input flex-1"
                  placeholder="例: 30 (30日後に削除)"
                />
                <button
                  @click="storageForm.reset_expiry = !storageForm.reset_expiry; if(storageForm.reset_expiry) storageForm.expiry_days = ''"
                  :class="storageForm.reset_expiry ? 'btn btn-primary text-xs' : 'btn btn-secondary text-xs'"
                >
                  {{ storageForm.reset_expiry ? '✓ 無期限にする' : '無期限にする' }}
                </button>
              </div>
              <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">アップロード後、指定した日数が経過したファイルを無効化（削除対象）にします</p>
            </div>
          </div>

          <div class="flex gap-2 mt-6">
            <button @click="updateStorageSettings" class="btn btn-primary flex-1">保存</button>
            <button @click="showStorageModal = false" class="btn btn-secondary flex-1">キャンセル</button>
          </div>
        </div>
      </div>
    </div>

    <!-- Delete Confirmation Modal -->
    <div v-if="showDeleteConfirm" class="fixed inset-0 z-50 overflow-y-auto bg-slate-900/60 px-4 py-8 backdrop-blur-sm" @click.self="showDeleteConfirm = false">
      <div class="mx-auto max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-lg dark:border-slate-700 dark:bg-slate-800">
        <div class="mt-3">
          <h3 class="text-lg font-medium leading-6 text-slate-900 dark:text-slate-100 mb-4">ユーザーを削除</h3>
          <p class="text-sm text-slate-700 dark:text-slate-300 mb-2">
            <strong>{{ deleteTarget?.email }}</strong> を削除しますか？
          </p>
          <p class="text-sm text-red-600 mb-4">
            このユーザーのプロジェクト・ファイル等すべてのデータが削除されます。この操作は取り消せません。
          </p>
          <div class="flex gap-2">
            <button @click="confirmDeleteUser" class="btn btn-danger flex-1">削除する</button>
            <button @click="showDeleteConfirm = false; deleteTarget = null" class="btn btn-secondary flex-1">キャンセル</button>
          </div>
        </div>
      </div>
    </div>

    <!-- Create Invitation Modal -->
    <div v-if="showInviteModal" class="fixed inset-0 z-50 overflow-y-auto bg-slate-900/60 px-4 py-8 backdrop-blur-sm" @click.self="showInviteModal = false">
      <div class="mx-auto max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-lg dark:border-slate-700 dark:bg-slate-800">
        <div class="mt-3">
          <h3 class="text-lg font-medium leading-6 text-slate-900 dark:text-slate-100 mb-4">招待メールを送信</h3>
          <p class="text-sm text-slate-500 dark:text-slate-400 mb-4">
            指定したメールアドレスに招待メールを送信します。受信者はメール内のリンクからパスワードを設定して登録できます。
          </p>
          <div class="space-y-4">
            <div>
              <label class="form-label">送信先メールアドレス <span class="text-red-500">*</span></label>
              <input
                v-model="newInvite.invite_email"
                type="email"
                required
                class="mt-1 input w-full"
                placeholder="user@example.com"
              />
            </div>
            <div>
              <label class="form-label">権限</label>
              <select v-model="newInvite.site_role" class="mt-1 input w-full">
                <option value="normal">通常ユーザー</option>
                <option value="super_admin">サイト管理者</option>
              </select>
            </div>
            <div>
              <label class="form-label">有効期限（日数）</label>
              <input
                v-model.number="newInvite.expires_in_days"
                type="number"
                min="1"
                max="30"
                class="mt-1 input w-full"
              />
              <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">1日〜30日で設定してください</p>
            </div>
          </div>
          <div class="flex gap-2 mt-6">
            <button @click="createInvitation" class="btn btn-primary flex-1">
              送信
            </button>
            <button @click="showInviteModal = false" class="btn btn-secondary flex-1">
              キャンセル
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Show Invite URL Modal -->
    <div v-if="showInviteUrlModal" class="fixed inset-0 z-50 overflow-y-auto bg-slate-900/60 px-4 py-8 backdrop-blur-sm" @click.self="showInviteUrlModal = false">
      <div class="mx-auto max-w-xl rounded-xl border border-slate-200 bg-white p-6 shadow-lg dark:border-slate-700 dark:bg-slate-800">
        <div class="mt-3">
          <h3 class="text-lg font-medium leading-6 text-slate-900 dark:text-slate-100 mb-4">招待メールを送信しました</h3>
          <div class="bg-green-50 border border-green-200 dark:bg-green-900/20 dark:border-green-900/60 rounded-lg p-4 mb-4">
            <p class="text-sm text-green-800 dark:text-green-200">
              <strong>{{ createdInvite?.invite_email }}</strong> 宛に招待メールを送信しました。<br/>
              メール内のリンクからパスワードを設定して登録するよう伝えてください。
            </p>
          </div>
          <div class="bg-indigo-50 border border-indigo-200 dark:bg-indigo-900/20 dark:border-indigo-900/60 rounded-lg p-3 text-sm text-indigo-800 dark:text-indigo-200">
            <p><strong>権限:</strong> {{ createdInvite?.site_role === 'super_admin' ? 'サイト管理者' : '通常ユーザー' }}</p>
            <p><strong>有効期限:</strong> {{ new Date(createdInvite?.expires_at || '').toLocaleString('ja-JP') }}</p>
          </div>
          <div class="flex justify-end mt-6">
            <button @click="showInviteUrlModal = false" class="btn btn-primary">
              閉じる
            </button>
          </div>
        </div>
      </div>
    </div>
    </div>
  </AppLayout>
</template>

