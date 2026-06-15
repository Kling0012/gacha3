import apiClient from './client'
import type { User, AuthResponse, LoginRequest, Invitation, InvitationResponse, InvitationCreate, UserInvitationCreate, InviteValidateResponse, InviteRegisterRequest, ForgotPasswordRequest, ResetPasswordRequest } from '@/types'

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
}
