<script setup lang="ts">
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { computed, ref } from 'vue'

const router = useRouter()
const authStore = useAuthStore()

const isAuthenticated = computed(() => authStore.isAuthenticated)
const user = computed(() => authStore.user)
const mobileMenuOpen = ref(false)

function handleLogout() {
  authStore.logout()
  router.push('/login')
}
</script>

<template>
  <header class="bg-white dark:bg-slate-800 border-b border-gray-200 dark:border-slate-700 sticky top-0 z-20">
    <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div class="flex items-center justify-between h-14">
        <!-- Logo -->
        <router-link to="/" class="flex items-center gap-2 text-lg font-bold text-primary-600 dark:text-primary-400 hover:text-primary-700 dark:hover:text-primary-300 transition-colors">
          <span class="text-xl">🎁</span>
          <span class="hidden sm:inline">ガチャツール3.0</span>
          <span class="sm:hidden text-sm">ガチャツール</span>
        </router-link>

        <!-- Desktop nav -->
        <nav v-if="isAuthenticated" class="hidden md:flex items-center gap-1">
          <router-link
            to="/my-projects"
            class="px-3 py-1.5 rounded-lg text-sm font-medium text-gray-600 dark:text-slate-400 hover:bg-gray-100 dark:hover:bg-slate-700 hover:text-gray-900 dark:hover:text-slate-200 transition-colors"
          >
            マイページ
          </router-link>
          <router-link
            v-if="user?.site_role === 'super_admin'"
            to="/site-admin"
            class="px-3 py-1.5 rounded-lg text-sm font-medium text-purple-600 dark:text-purple-400 hover:bg-purple-50 dark:hover:bg-purple-900/20 transition-colors"
          >
            サイト管理
          </router-link>
        </nav>

        <!-- Desktop user -->
        <div v-if="isAuthenticated" class="hidden md:flex items-center gap-3">
          <span class="text-sm text-gray-500 dark:text-slate-400 truncate max-w-[200px]">{{ user?.email }}</span>
          <button @click="handleLogout" class="btn btn-secondary btn-sm">
            ログアウト
          </button>
        </div>

        <!-- Unauthenticated -->
        <router-link
          v-if="!isAuthenticated"
          to="/login"
          class="btn btn-primary btn-sm"
        >
          ログイン
        </router-link>

        <!-- Mobile menu button -->
        <button
          v-if="isAuthenticated"
          @click="mobileMenuOpen = !mobileMenuOpen"
          class="md:hidden p-1.5 rounded-lg text-gray-600 dark:text-slate-400 hover:bg-gray-100 dark:hover:bg-slate-700 transition-colors"
          aria-label="メニュー"
        >
          <svg v-if="!mobileMenuOpen" class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h16" />
          </svg>
          <svg v-else class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>
    </div>

    <!-- Mobile dropdown -->
    <Transition name="slide-down">
      <div
        v-if="mobileMenuOpen && isAuthenticated"
        class="md:hidden border-t border-gray-200 dark:border-slate-700 bg-white dark:bg-slate-800"
      >
        <div class="px-4 py-3 space-y-1">
          <div class="pb-2 mb-2 border-b border-gray-100 dark:border-slate-700">
            <p class="text-sm text-gray-600 dark:text-slate-400 truncate">{{ user?.email }}</p>
          </div>
          <router-link
            to="/my-projects"
            @click="mobileMenuOpen = false"
            class="block px-3 py-2 rounded-lg text-sm font-medium text-gray-700 dark:text-slate-300 hover:bg-gray-100 dark:hover:bg-slate-700 transition-colors"
          >
            マイページ
          </router-link>
          <router-link
            v-if="user?.site_role === 'super_admin'"
            to="/site-admin"
            @click="mobileMenuOpen = false"
            class="block px-3 py-2 rounded-lg text-sm font-medium text-purple-600 dark:text-purple-400 hover:bg-purple-50 dark:hover:bg-purple-900/20 transition-colors"
          >
            サイト管理
          </router-link>
          <button
            @click="handleLogout(); mobileMenuOpen = false"
            class="w-full text-left px-3 py-2 rounded-lg text-sm font-medium text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 transition-colors"
          >
            ログアウト
          </button>
        </div>
      </div>
    </Transition>
  </header>
</template>

<style scoped>
.slide-down-enter-active,
.slide-down-leave-active {
  transition: all 0.2s ease;
}
.slide-down-enter-from,
.slide-down-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>
