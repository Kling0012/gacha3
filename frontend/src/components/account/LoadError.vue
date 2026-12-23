<script setup lang="ts">
// 読めなかった時の空の画面（未ログインならログインへ、それ以外は一覧へ）。
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import Icon from '../Icon.vue'
import { errText } from './util.ts'

const props = defineProps<{ error: unknown; onRetry?: () => void }>()
const route = useRoute()
const login = computed(() => (props.error as { status?: number })?.status === 401)
</script>

<template>
  <div class="empty" role="alert">
    <Icon :name="login ? 'lock' : 'alert'" />
    <p>{{ login ? 'ログインが必要です' : errText(error, '読み込めませんでした') }}</p>
    <RouterLink v-if="login" class="btn primary" :to="{ path: '/login', query: { next: route.fullPath } }">ログイン</RouterLink>
    <div v-else-if="onRetry" class="row">
      <button class="btn primary" type="button" @click="onRetry()"><Icon name="refresh" size="sm" />もう一度読み込む</button>
      <RouterLink class="btn" to="/p">イベント一覧へ</RouterLink>
    </div>
    <RouterLink v-else class="btn" to="/p">イベント一覧へ</RouterLink>
  </div>
</template>
