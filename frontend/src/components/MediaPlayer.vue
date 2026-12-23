<script setup lang="ts">
// 受け取りページの音声・動画の再生（#386）。押された行にだけ出す（一覧を開いただけでは読み込まない）。
// 音声は audio controls、動画は video controls playsinline（iOS で全画面にならない）。
// 再生できない形式（canPlayType が空・読み込みの error）は部品を消して案内とダウンロードのボタンを出す
import { onMounted, ref } from 'vue'

const props = defineProps<{
  kind: 'voice' | 'video'
  mime: string | null
  src: string
  label?: string
  captionUrl?: string | null
  captionLang?: string | null
  transcript?: string | null
}>()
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
      <video v-else ref="media" controls playsinline autoplay preload="metadata" :aria-label="label" :src="src" @error="failed = true">
        <track v-if="captionUrl" kind="captions" :src="captionUrl" :srclang="captionLang || 'ja'" label="日本語" default />
      </video>
    </template>
    <details v-if="transcript?.trim()" class="rcv-transcript">
      <summary>文字起こしを表示</summary>
      <p class="rcv-transcript-body">{{ transcript }}</p>
    </details>
  </div>
</template>

<style scoped>
.rcv-play { flex: 1 0 100%; min-width: 0; display: grid; gap: var(--space-2); justify-items: start; }
.rcv-play audio { width: 100%; max-width: 420px; min-width: 0; min-height: 44px; }
.rcv-play video { width: 100%; max-width: 480px; max-height: 60vh; min-width: 0; border-radius: var(--radius-md); background: var(--color-muted); }
.rcv-transcript { width: 100%; max-width: 480px; border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-surface); }
.rcv-transcript > summary { cursor: pointer; padding: var(--space-2) var(--space-3); font-size: var(--text-sm); font-weight: 600; min-height: 44px; display: flex; align-items: center; }
.rcv-transcript-body { margin: 0; padding: 0 var(--space-3) var(--space-3); font-size: var(--text-sm); line-height: 1.7; white-space: pre-wrap; word-break: break-word; }
</style>
