<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { authApi } from '@/api/auth'
import AppLayout from '@/components/common/AppLayout.vue'
import Badge from '@/components/common/Badge.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorMessage from '@/components/common/ErrorMessage.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import type { Invitation, InvitationResponse } from '@/types'

const invitations = ref<Invitation[]>([])
const createdInvite = ref<InvitationResponse | null>(null)
const inviteEmail = ref('')
const expiresInDays = ref(7)
const isLoading = ref(true)
const isCreating = ref(false)
const deletingId = ref<number | null>(null)
const error = ref('')
const createError = ref('')
const copyMessage = ref('')

const activeInvitations = computed(() =>
  invitations.value.filter(invitation => !invitation.is_used && !invitation.is_expired).length
)

async function loadInvitations() {
  try {
    isLoading.value = true
    error.value = ''
    invitations.value = await authApi.listInvitations()
  } catch (e: any) {
    error.value = e.response?.data?.detail || '招待一覧の読み込みに失敗しました'
  } finally {
    isLoading.value = false
  }
}

async function createInvitation() {
  isCreating.value = true
  createError.value = ''
  copyMessage.value = ''

  try {
    const payload: { invite_email?: string; expires_in_days: number } = {
      expires_in_days: expiresInDays.value,
    }
    if (inviteEmail.value.trim()) {
      payload.invite_email = inviteEmail.value.trim()
    }
    createdInvite.value = await authApi.createInvitation(payload)
    inviteEmail.value = ''
    expiresInDays.value = 7
    await loadInvitations()
  } catch (e: any) {
    createError.value = e.response?.data?.detail || '招待URLの発行に失敗しました'
  } finally {
    isCreating.value = false
  }
}

async function copyUrl(url: string) {
  copyMessage.value = ''
  try {
    await navigator.clipboard.writeText(url)
    copyMessage.value = '招待URLをコピーしました'
  } catch {
    copyMessage.value = '招待URLのコピーに失敗しました'
  }
}

async function deleteInvitation(invitation: Invitation) {
  deletingId.value = invitation.id
  error.value = ''

  try {
    await authApi.deleteInvitation(invitation.id)
    if (createdInvite.value?.id === invitation.id) {
      createdInvite.value = null
    }
    await loadInvitations()
  } catch (e: any) {
    error.value = e.response?.data?.detail || '招待の削除に失敗しました'
  } finally {
    deletingId.value = null
  }
}

function inviteUrl(token: string): string {
  return `${window.location.origin}/invite?token=${token}`
}

function formatDate(value: string): string {
  return new Date(value).toLocaleString('ja-JP')
}

function statusVariant(invitation: Invitation): 'success' | 'warning' | 'gray' {
  if (invitation.is_used) return 'success'
  if (invitation.is_expired) return 'gray'
  return 'warning'
}

function statusLabel(invitation: Invitation): string {
  if (invitation.is_used) return '使用済み'
  if (invitation.is_expired) return '期限切れ'
  return '未使用'
}

onMounted(() => {
  void loadInvitations()
})
</script>

<template>
  <AppLayout>
    <div class="mx-auto max-w-5xl space-y-6">
      <div class="page-header flex-col !items-start gap-4 md:flex-row md:items-center">
        <div>
          <h1 class="page-title">招待</h1>
          <p class="page-subtitle">新しい通常ユーザーを招待するURLを発行します</p>
        </div>
        <Badge variant="primary">有効な招待 {{ activeInvitations }}件</Badge>
      </div>

      <div class="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <form class="card" @submit.prevent="createInvitation">
          <div class="card-header">
            <h2 class="card-title">招待URLを発行</h2>
          </div>
          <div class="card-body space-y-4">
            <ErrorMessage v-if="createError" :message="createError" />

            <div class="form-group">
              <label for="invite-email" class="form-label">招待先メールアドレス（任意）</label>
              <input
                id="invite-email"
                v-model="inviteEmail"
                type="email"
                class="input"
                placeholder="new-user@example.com（未入力なら登録画面で入力）"
              />
            </div>

            <div class="form-group">
              <label for="invite-days" class="form-label">有効期限（日）</label>
              <input
                id="invite-days"
                v-model.number="expiresInDays"
                type="number"
                min="1"
                max="30"
                class="input"
                required
              />
              <p class="form-hint">1日から30日の範囲で設定できます</p>
            </div>

            <button type="submit" :disabled="isCreating" class="btn btn-primary w-full">
              {{ isCreating ? '発行中...' : '招待URLを発行' }}
            </button>
          </div>
        </form>

        <div class="card">
          <div class="card-header">
            <h2 class="card-title">発行した招待URL</h2>
          </div>
          <div class="card-body">
            <div v-if="createdInvite" class="space-y-4">
              <div>
                <p class="text-sm font-medium text-slate-700 dark:text-slate-300">{{ createdInvite.invite_email || '（メール指定なし — 登録画面で入力）' }}</p>
                <p class="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  有効期限: {{ formatDate(createdInvite.expires_at) }}
                </p>
              </div>
              <div class="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-900/40">
                <p class="break-all text-sm text-slate-700 dark:text-slate-300">{{ createdInvite.invite_url }}</p>
              </div>
              <div class="flex flex-wrap items-center gap-3">
                <button type="button" class="btn btn-secondary" @click="copyUrl(createdInvite.invite_url)">
                  URLをコピー
                </button>
                <span v-if="copyMessage" class="text-sm text-slate-500 dark:text-slate-400">{{ copyMessage }}</span>
              </div>
            </div>
            <p v-else class="text-sm text-slate-500 dark:text-slate-400">
              招待URLを発行するとここに表示されます。
            </p>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header flex items-center justify-between">
          <h2 class="card-title">招待一覧</h2>
          <button class="btn btn-secondary btn-sm" type="button" @click="loadInvitations">
            更新
          </button>
        </div>

        <LoadingSpinner v-if="isLoading" size="lg" class="py-10" />
        <div v-else class="card-body">
          <ErrorMessage v-if="error" :message="error" :on-retry="loadInvitations" />
          <EmptyState
            v-else-if="invitations.length === 0"
            icon="✉️"
            title="招待はありません"
            description="最初の招待URLを発行してください。"
          />

          <div v-else class="table-container">
            <table class="table">
              <thead>
                <tr>
                  <th>メールアドレス</th>
                  <th>状態</th>
                  <th>有効期限</th>
                  <th>作成日</th>
                  <th class="text-right">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="invitation in invitations" :key="invitation.id">
                  <td class="font-medium text-slate-900 dark:text-slate-100">
                    {{ invitation.invite_email }}
                  </td>
                  <td>
                    <Badge :variant="statusVariant(invitation)">{{ statusLabel(invitation) }}</Badge>
                  </td>
                  <td>{{ formatDate(invitation.expires_at) }}</td>
                  <td>{{ formatDate(invitation.created_at) }}</td>
                  <td class="text-right">
                    <div class="flex justify-end gap-3">
                      <button
                        type="button"
                        class="text-sm font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300"
                        @click="copyUrl(inviteUrl(invitation.token))"
                      >
                        コピー
                      </button>
                      <button
                        v-if="!invitation.is_used"
                        type="button"
                        class="text-sm font-medium text-red-600 hover:text-red-700 dark:text-red-400 dark:hover:text-red-300 disabled:opacity-50"
                        :disabled="deletingId === invitation.id"
                        @click="deleteInvitation(invitation)"
                      >
                        {{ deletingId === invitation.id ? '削除中...' : '削除' }}
                      </button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  </AppLayout>
</template>
