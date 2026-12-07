<script setup lang="ts">
// 受け取りページの音声・動画の再生（#386）。押された行にだけ出す（一覧を開いただけでは読み込まない）。
// 音声は audio controls、動画は video controls playsinline（iOS で全画面にならない）。
// 再生できない形式（canPlayType が空・読み込みの error）は部品を消して案内とダウンロードのボタンを出す
import { onMounted, ref } from 'vue'

const props = defineProps<{ kind: 'voice' | 'video'; mime: string | null; src: string; label?: string }>()
const emit = defineEmits<{ save: [] }>()
const media = ref<HTMLMediaElement>()
const failed = ref(false)

onMounted(() => {
  // サーバーから受け取った mime をそのまま渡す。空ならこの端末では再生できない
  if (media.value && !media.value.canPlayType(props.mime ?? '')) failed.value = true
})
</script>

<template>
  <div class="rcv-play">
    <template v-if="failed">
      <span class="small" role="status">この形式はここでは再生できません</span>
      <button class="btn sm" type="button" @click="emit('save')">ダウンロード</button>
    </template>
    <template v-else>
      <audio v-if="kind === 'voice'" ref="media" controls autoplay preload="metadata" :aria-label="label" :src="src" @error="failed = true" />
      <video v-else ref="media" controls playsinline autoplay preload="metadata" :aria-label="label" :src="src" @error="failed = true" />
    </template>
  </div>
</template>

<style scoped>
.rcv-play { flex: 1 0 100%; min-width: 0; display: grid; gap: var(--space-2); justify-items: start; }
.rcv-play audio { width: 100%; max-width: 420px; min-width: 0; min-height: 44px; }
.rcv-play video { width: 100%; max-width: 480px; max-height: 60vh; min-width: 0; border-radius: var(--radius-md); background: var(--color-muted); }
</style>
