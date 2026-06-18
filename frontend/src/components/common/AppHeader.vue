<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const router = useRouter()

const isAuthenticated = computed(() => authStore.isAuthenticated)
const userEmail = computed(() => authStore.user?.email || '')
const isSuperAdmin = computed(() => authStore.user?.site_role === 'super_admin')

async function handleLogout() {
  await authStore.logout()
  router.push('/login')
}
</script>

<template>
  <header class="sticky top-0 z-40 bg-white/80 backdrop-blur-md border-b border-slate-200 dark:bg-slate-900/80 dark:border-slate-700">
    <div class="max-w-7xl mx-auto px-4 sm:px-6">
      <div class="flex items-center justify-between h-14">
        <!-- Logo -->
        <router-link to="/" class="flex items-center gap-2 text-lg font-bold text-indigo-600 dark:text-indigo-400 hover:opacity-80 transition-opacity">
          <svg class="w-7 h-7" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/>
            <polyline points="3.27 6.96 12 12.01 20.73 6.96"/>
            <line x1="12" y1="22.08" x2="12" y2="12"/>
          </svg>
          <span>ガチャボックス</span>
        </router-link>

        <!-- Navigation -->
        <nav class="flex items-center gap-1">
          <template v-if="isAuthenticated">
            <router-link
              to="/my-projects"
              class="px-3 py-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-lg transition-colors dark:text-slate-300 dark:hover:text-slate-100 dark:hover:bg-slate-800"
              active-class="text-indigo-600 bg-indigo-50 dark:text-indigo-400 dark:bg-indigo-900/20"
            >
              マイプロジェクト
            </router-link>
            <router-link
              to="/invitations"
              class="px-3 py-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-lg transition-colors dark:text-slate-300 dark:hover:text-slate-100 dark:hover:bg-slate-800"
              active-class="text-indigo-600 bg-indigo-50 dark:text-indigo-400 dark:bg-indigo-900/20"
            >
              招待
            </router-link>
            <router-link
              v-if="isSuperAdmin"
              to="/site-admin"
              class="px-3 py-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-lg transition-colors dark:text-slate-300 dark:hover:text-slate-100 dark:hover:bg-slate-800"
              active-class="text-indigo-600 bg-indigo-50 dark:text-indigo-400 dark:bg-indigo-900/20"
            >
              サイト管理
            </router-link>
          </template>
        </nav>

        <!-- User Menu -->
        <div class="flex items-center gap-2">
          <template v-if="isAuthenticated">
            <span class="hidden sm:block text-sm text-slate-500 dark:text-slate-400">{{ userEmail }}</span>
            <button
              @click="handleLogout"
              class="px-3 py-1.5 text-sm font-medium text-slate-600 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors dark:text-slate-300 dark:hover:text-red-400 dark:hover:bg-red-900/20"
            >
              ログアウト
            </button>
          </template>
          <template v-else>
            <router-link
              to="/login"
              class="px-4 py-1.5 text-sm font-semibold text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg transition-colors"
            >
              ログイン
            </router-link>
          </template>
        </div>
      </div>
    </div>
  </header>
</template>
