import apiClient from './client'
import type { User, AuthResponse, LoginRequest, Invitation, InvitationResponse, InvitationCreate, UserInvitationCreate, InviteValidateResponse, InviteRegisterRequest, ForgotPasswordRequest, ResetPasswordRequest, CreateUserRequest } from '@/types'

export const authApi = {
  async login(data: LoginRequest): Promise<AuthResponse> {
    const response = await apiClient.post<AuthResponse>('/auth/login', data)
    return response.data
  },

  async getMe(): Promise<{ user: User }> {
    const response = await apiClient.get<{ user: User }>('/auth/me')
    return response.data
  },

  // ==================== Invitation APIs ====================

  async validateInvitation(token: string): Promise<InviteValidateResponse> {
    const response = await apiClient.get<InviteValidateResponse>('/auth/invite/validate', {
      params: { token }
    })
    return response.data
  },

  async registerWithInvitation(data: InviteRegisterRequest): Promise<AuthResponse> {
    const response = await apiClient.post<AuthResponse>('/auth/invite/register', data)
    return response.data
  },

  async createInvitation(data: UserInvitationCreate): Promise<InvitationResponse> {
    const response = await apiClient.post<InvitationResponse>('/auth/invitations', data)
    return response.data
  },

  async listInvitations(): Promise<Invitation[]> {
    const response = await apiClient.get<Invitation[]>('/auth/invitations')
    return response.data
  },

  async deleteInvitation(invitationId: number): Promise<{ message: string }> {
    const response = await apiClient.delete<{ message: string }>(`/auth/invitations/${invitationId}`)
    return response.data
  },

  // ==================== Admin Invitation APIs (super_admin only, cookie auth) ====================

  async createAdminInvitation(data: InvitationCreate): Promise<InvitationResponse> {
    const response = await apiClient.post<InvitationResponse>('/auth/admin/invitations', data)
    return response.data
  },

  async listAdminInvitations(): Promise<Invitation[]> {
    const response = await apiClient.get<Invitation[]>('/auth/admin/invitations')
    return response.data
  },

  async deleteAdminInvitation(invitationId: number): Promise<{ message: string }> {
    const response = await apiClient.delete<{ message: string }>(`/auth/admin/invitations/${invitationId}`)
    return response.data
  },

  // ==================== Password Reset APIs ====================

  async forgotPassword(data: ForgotPasswordRequest): Promise<{ message: string }> {
    const response = await apiClient.post<{ message: string }>('/auth/forgot-password', data)
    return response.data
  },

  async resetPassword(data: ResetPasswordRequest): Promise<AuthResponse> {
    const response = await apiClient.post<AuthResponse>('/auth/reset-password', data)
    return response.data
  },

  // ==================== Site User Management APIs (super_admin only, cookie auth) ====================

  async listAdminUsers(): Promise<User[]> {
    const response = await apiClient.get<User[]>('/auth/admin/users')
    return response.data
  },

  async createAdminUser(data: CreateUserRequest & { site_role?: string }): Promise<User> {
    const response = await apiClient.post<User>('/auth/admin/users', data, {
      params: { site_role: data.site_role || 'normal' }
    })
    return response.data
  },

  async updateAdminUserRole(userId: number, siteRole: string): Promise<{ message: string; user: User }> {
    const response = await apiClient.patch<{ message: string; user: User }>(
      `/auth/admin/users/${userId}/role`,
      null,
      { params: { site_role: siteRole } }
    )
    return response.data
  },

  async toggleAdminUserActive(userId: number, isActive: boolean): Promise<{ message: string; user: User }> {
    const response = await apiClient.patch<{ message: string; user: User }>(
      `/auth/admin/users/${userId}/active`,
      null,
      { params: { is_active: isActive } }
    )
    return response.data
  },

  async updateAdminUserStorage(
    userId: number,
    data: {
      storage_quota_bytes?: number | null
      file_expiry_days?: number | null
      reset_quota?: boolean
      reset_expiry?: boolean
    }
  ): Promise<{ message: string }> {
    const response = await apiClient.patch<{ message: string }>(
      `/auth/admin/users/${userId}/storage`,
      data
    )
    return response.data
  },

  async changeAdminUserPassword(userId: number, newPassword: string): Promise<{ message: string }> {
    const response = await apiClient.patch<{ message: string }>(
      `/auth/admin/users/${userId}/password`,
      { new_password: newPassword }
    )
    return response.data
  },

  async deleteAdminUser(userId: number): Promise<{ message: string }> {
    const response = await apiClient.delete<{ message: string }>(`/auth/admin/users/${userId}`)
    return response.data
  },
}
