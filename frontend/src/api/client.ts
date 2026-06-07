import axios, { type AxiosInstance, type AxiosError, type InternalAxiosRequestConfig } from 'axios'
import type { ApiError } from '@/types'

const API_BASE_URL = import.meta.env.VITE_API_URL || ''

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean
}

// Create axios instance
// withCredentials: true allows cookies to be sent with requests
const apiClient: AxiosInstance = axios.create({
  baseURL: `${API_BASE_URL}/api`,
  headers: {
    'Content-Type': 'application/json',
  },
  withCredentials: true,  // Important: Send cookies with requests
})

// Request interceptor
// Note: No need to manually add Authorization header - cookies are sent automatically
apiClient.interceptors.request.use(
  (config) => {
    // Cookies are sent automatically with withCredentials: true
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

// Response interceptor - handle errors
apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ApiError>) => {
    if (error.response?.status === 401) {
      const originalRequest = error.config as RetryableRequestConfig | undefined
      // /auth/me や /auth/logout は認証チェック自体のエンドポイントのため
      // インターセプターでのリダイレクトを除外する（認証ストアが処理する）
      const url = error.config?.url || ''
      const isLoginEndpoint = url.includes('/auth/login')
      const isLogoutEndpoint = url.includes('/auth/logout')
      const isRefreshEndpoint = url.includes('/auth/refresh')
      const isAuthCheckEndpoint = url.includes('/auth/me')
      const canRefresh = originalRequest && !originalRequest._retry && !isLoginEndpoint && !isLogoutEndpoint && !isRefreshEndpoint

      if (canRefresh) {
        originalRequest._retry = true
        try {
          await apiClient.post('/auth/refresh')
          return apiClient(originalRequest)
        } catch {
          if (!isAuthCheckEndpoint) {
            window.location.href = '/login'
          }
        }
      }

      const isAuthEndpoint = isAuthCheckEndpoint || isLogoutEndpoint || isLoginEndpoint || isRefreshEndpoint
      if (!isAuthEndpoint) {
        // 保護されたAPIが401を返したときのみリダイレクト
        window.location.href = '/login'
      }
    }
    return Promise.reject(error)
  }
)

export default apiClient
