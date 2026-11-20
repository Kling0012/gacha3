import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import apiClient from '@/api/client'
import type { User, LoginRequest, RegisterRequest, AuthResponse } from '@/types'

const AUTH_HINT_COOKIE_NAME = 'auth_hint'
const LOGIN_REQUEST_TIMEOUT_MS = 10_000

function hasCookie(name: string): boolean {
  if (typeof document === 'undefined') return false
  const encodedName = `${encodeURIComponent(name)}=`
  return document.cookie
    .split(';')
    .map(cookie => cookie.trim())
    .some(cookie => cookie.startsWith(encodedName))
}

export const useAuthStore = defineStore('auth', () => {
  // State
  const user = ref<User | null>(null)
  // Note: token is kept for backward compatibility but now stored in HttpOnly cookie
  const token = ref<string | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const initialized = ref(false)

  // Getters
  // Authenticated if we have user data (cookie-based auth)
  const isAuthenticated = computed(() => !!user.value)

  // Actions
  async function login(credentials: LoginRequest) {
    loading.value = true
    error.value = null

    try {
      const response = await apiClient.post<AuthResponse>('/auth/login', credentials, {
        timeout: LOGIN_REQUEST_TIMEOUT_MS,
      })
      const { user: userData } = response.data

      // Token is now stored in HttpOnly cookie, no need to store in localStorage
      user.value = userData
      initialized.value = true

      return true
    } catch (e: any) {
      if (e.code === 'ECONNABORTED' || e.code === 'ETIMEDOUT') {
        error.value = 'ログイン処理がタイムアウトしました。接続状態を確認して再度お試しください'
      } else if (e.request && !e.response) {
        error.value = 'サーバーに接続できません。接続状態を確認して再度お試しください'
      } else {
        error.value = e.response?.data?.detail || 'ログインに失敗しました'
      }
      return false
    } finally {
      loading.value = false
    }
  }

  async function register(credentials: RegisterRequest) {
    loading.value = true
    error.value = null

    try {
      const response = await apiClient.post<AuthResponse>('/auth/register', credentials)
      const { user: userData } = response.data

      user.value = userData
      initialized.value = true

      return true
    } catch (e: any) {
      error.value = e.response?.data?.detail || '登録に失敗しました'
      return false
    } finally {
      loading.value = false
    }
  }

  async function fetchUser() {
    loading.value = true
    try {
      const response = await apiClient.get<{ user: User }>('/auth/me')
      user.value = response.data.user
      return true
    } catch {
      logout()
      return false
    } finally {
      loading.value = false
    }
  }

  async function logout() {
    try {
      await apiClient.post('/auth/logout')
    } catch {
      // Ignore logout errors
    }
    user.value = null
    token.value = null
  }

  async function initialize() {
    if (initialized.value) return
    // Try to fetch user data (cookie will be sent automatically)
    await fetchUser()
    initialized.value = true
  }

  function setAuth(accessToken: string, userData: User) {
    token.value = accessToken
    user.value = userData
    initialized.value = true
  }

  function setUser(userData: User) {
    user.value = userData
    initialized.value = true
  }

  function hasAuthHint() {
    return hasCookie(AUTH_HINT_COOKIE_NAME)
  }

  return {
    // State
    user,
    token,
    loading,
    error,
    initialized,
    // Getters
    isAuthenticated,
    // Actions
    login,
    register,
    fetchUser,
    logout,
    initialize,
    setAuth,
    setUser,
    hasAuthHint,
  }
})
