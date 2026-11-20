<script setup lang="ts">
import { computed } from 'vue'
import { useAuthStore } from '@/stores/auth'
import AppLayout from '@/components/common/AppLayout.vue'

const authStore = useAuthStore()
const userEmail = computed(() => authStore.user?.email || '')
</script>

<template>
  <AppLayout>
    <div class="max-w-5xl mx-auto">
      <div class="page-header">
        <div>
          <h1 class="page-title">サイト管理</h1>
          <p class="page-subtitle">{{ userEmail }}</p>
        </div>
      </div>

      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <router-link to="/site-admin/users" class="card card-hover">
          <div class="card-body">
            <div class="flex items-center justify-between gap-4">
              <div>
                <h2 class="text-lg font-semibold text-gray-900 dark:text-slate-100">ユーザー管理</h2>
                <p class="mt-1 text-sm text-gray-500 dark:text-slate-400">ユーザー、権限、招待URL、ストレージ設定を管理します</p>
              </div>
              <span class="text-2xl">👥</span>
            </div>
          </div>
        </router-link>
      </div>
    </div>
  </AppLayout>
</template>
