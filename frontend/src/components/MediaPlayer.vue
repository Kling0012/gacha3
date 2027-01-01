<script setup lang="ts">
// 受け取りページの音声・動画の再生と画像の表示（#386）。押された行にだけ出す（一覧を開いただけでは読み込まない）。
// 音声は audio controls、動画は video controls playsinline（iOS で全画面にならない）、画像は img。
// 再生・表示できない形式（canPlayType が空・読み込みの error）は部品を消して案内とダウンロードのボタンを出す
import { onMounted, ref } from 'vue'

const props = defineProps<{ kind: 'voice' | 'video' | 'image'; mime: string | null; src: string; label?: string }>()
const emit = defineEmits<{ save: [] }>()
const media = ref<HTMLMediaElement>()
const failed = ref(false)

onMounted(() => {
  if (props.kind === 'image') {
    if (!props.src) failed.value = true
    return
  }
  // サーバーから受け取った mime をそのまま渡す。空ならこの端末では再生できない
  if (media.value && !media.value.canPlayType(props.mime ?? '')) failed.value = true
})
</script>

<template>
  <div class="rcv-play">
    <template v-if="failed">
      <span class="small" role="status">{{ kind === 'image' ? 'この画像はここでは表示できません' : 'この形式はここでは再生できません' }}</span>
      <button class="btn sm" type="button" @click="emit('save')">ダウンロード</button>
    </template>
    <template v-else-if="kind === 'image'">
      <div class="rcv-img-frame">
        <img :src="src" :alt="label ?? ''" decoding="async" @error="failed = true" />
      </div>
      <button class="btn sm" type="button" @click="emit('save')">ダウンロード</button>
    </template>
    <template v-else>
      <audio v-if="kind === 'voice'" ref="media" controls autoplay preload="metadata" :aria-label="label" :src="src" @error="failed = true" />
      <video v-else ref="media" controls playsinline autoplay preload="metadata" :aria-label="label" :src="src" @error="failed = true" />
    </template>
  </div>
</template>

<style scoped>
.rcv-play { flex: 1 0 100%; min-width: 0; display: grid; gap: var(--space-2); justify-items: start; padding-top: var(--space-2); }
.rcv-play audio { width: 100%; max-width: 420px; min-width: 0; min-height: 44px; }
.rcv-play video { width: 100%; max-width: 480px; max-height: 60vh; min-width: 0; border-radius: var(--radius-md); background: var(--color-muted); }
.rcv-img-frame { max-width: 100%; padding: var(--space-3); border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-muted); }
.rcv-img-frame img { display: block; max-width: 100%; max-height: min(360px, 60vh); width: auto; height: auto; object-fit: contain; border-radius: var(--radius-sm); }
</style>
