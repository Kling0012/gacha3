import axios, { type AxiosInstance, type AxiosError } from 'axios'
import type { ApiError } from '@/types'

const API_BASE_URL = import.meta.env.VITE_API_URL || ''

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
  (error: AxiosError<ApiError>) => {
    if (error.response?.status === 401) {
      // /auth/me や /auth/logout は認証チェック自体のエンドポイントのため
      // インターセプターでのリダイレクトを除外する（認証ストアが処理する）
      const url = error.config?.url || ''
      const isAuthEndpoint = url.includes('/auth/me') || url.includes('/auth/logout') || url.includes('/auth/login')
      if (!isAuthEndpoint) {
        // 保護されたAPIが401を返したときのみリダイレクト
        window.location.href = '/login'
      }
    }
    return Promise.reject(error)
  }
)

export default apiClient
