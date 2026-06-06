import apiClient from './client'
import type { User, AuthResponse, LoginRequest, InviteValidateResponse, InviteRegisterRequest, ForgotPasswordRequest, ResetPasswordRequest } from '@/types'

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
