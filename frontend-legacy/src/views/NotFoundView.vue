<script setup lang="ts">
import { useRouter } from 'vue-router'

const router = useRouter()
</script>

<template>
  <div class="min-h-screen flex items-center justify-center bg-gray-100">
    <div class="text-center">
      <h1 class="text-6xl font-bold text-gray-800 mb-4">404</h1>
      <p class="text-xl text-gray-600 mb-8">ページが見つかりません</p>
      <button @click="router.push('/')" class="btn btn-primary">
        ホームに戻る
      </button>
    </div>
  </div>
</template>
