import axios from 'axios'
import type { User, Invitation, InvitationCreate, InvitationResponse } from '@/types'

// 管理者API専用クライアント（Viteプロキシ経由）
const ADMIN_API_URL = import.meta.env.VITE_ADMIN_API_URL || ''

// 管理者APIのBasic認証情報（環境変数から取得・フォールバックなし）
const ADMIN_USERNAME = import.meta.env.VITE_ADMIN_USERNAME
const ADMIN_PASSWORD = import.meta.env.VITE_ADMIN_PASSWORD

if (!ADMIN_USERNAME || !ADMIN_PASSWORD) {
  throw new Error(
    'VITE_ADMIN_USERNAME / VITE_ADMIN_PASSWORD が未設定です。' +
    'frontend/.env に設定してください（既定の資格情報は提供しません）'
  )
}

// Basic認証ヘッダーを作成
const basicAuthHeader = 'Basic ' + btoa(`${ADMIN_USERNAME}:${ADMIN_PASSWORD}`)

// 管理者API専用のaxiosインスタンス
const adminApiClient = axios.create({
  baseURL: `${ADMIN_API_URL}/admin`,
  headers: {
    'Content-Type': 'application/json',
    'Authorization': basicAuthHeader
  }
})

export interface AdminStats {
  users: {
    total: number
    active: number
    super_admins: number
  }
  projects: {
    total: number
  }
}

export interface CreateUserRequest {
  email: string
  password: string
  username?: string
}

export const adminApi = {
  async getStats(): Promise<AdminStats> {
    const response = await adminApiClient.get<AdminStats>('/stats')
    return response.data
  },

  async listUsers(): Promise<User[]> {
    const response = await adminApiClient.get<User[]>('/users')
    return response.data
  },

  async getUser(userId: number): Promise<User> {
    const response = await adminApiClient.get<User>(`/users/${userId}`)
    return response.data
  },

  async createUser(data: CreateUserRequest & { site_role?: string }): Promise<User> {
    const response = await adminApiClient.post<User>('/users', data, {
      params: { site_role: data.site_role || 'normal' }
    })
    return response.data
  },

  async updateUserRole(userId: number, siteRole: string): Promise<{ message: string; user: User }> {
    const response = await adminApiClient.patch<{ message: string; user: User }>(
      `/users/${userId}/role`,
      null,
      { params: { site_role: siteRole } }
    )
    return response.data
  },

  async toggleUserActive(userId: number, isActive: boolean): Promise<{ message: string; user: User }> {
    const response = await adminApiClient.patch<{ message: string; user: User }>(
      `/users/${userId}/active`,
      null,
      { params: { is_active: isActive } }
    )
    return response.data
  },

  async deleteUser(userId: number): Promise<{ message: string }> {
    const response = await adminApiClient.delete<{ message: string }>(`/users/${userId}`)
    return response.data
  },

  async changePassword(userId: number, newPassword: string): Promise<{ message: string }> {
    const response = await adminApiClient.patch<{ message: string }>(
      `/users/${userId}/password`,
      { new_password: newPassword }
    )
    return response.data
  },

  // ==================== Invitation APIs ====================

  async createInvitation(data: InvitationCreate): Promise<InvitationResponse> {
    const response = await adminApiClient.post<InvitationResponse>('/invitations', data)
    return response.data
  },

  async listInvitations(): Promise<Invitation[]> {
    const response = await adminApiClient.get<Invitation[]>('/invitations')
    return response.data
  },

  async deleteInvitation(invitationId: number): Promise<{ message: string }> {
    const response = await adminApiClient.delete<{ message: string }>(`/invitations/${invitationId}`)
    return response.data
  },

  // ==================== Storage Settings APIs ====================

  async updateUserStorage(
    userId: number,
    data: {
      storage_quota_bytes?: number | null
      file_expiry_days?: number | null
      reset_quota?: boolean
      reset_expiry?: boolean
    }
  ): Promise<{ message: string }> {
    const response = await adminApiClient.patch<{ message: string }>(
      `/users/${userId}/storage`,
      data
    )
    return response.data
  },
}
