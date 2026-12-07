<script setup lang="ts">
// 景品を 1 行 1 つでまとめて足す（役職ガチャなど）。等級は親の「追加する景品のレアリティ」を使う。
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import { parsePaste, PASTE_MAX } from '../domain/paste.ts'

const props = defineProps<{ existing: string[]; busy?: boolean }>()
const emit = defineEmits<{ add: [names: string[]] }>()
const text = ref('')
const parsed = computed(() => parsePaste(text.value, props.existing))
function submit() {
  if (!parsed.value.names.length) return
  emit('add', parsed.value.names)
  text.value = ''
}
</script>

<template>
  <details class="folds paste">
    <summary>まとめて貼る</summary>
    <form class="stack" novalidate @submit.prevent="submit">
      <label class="field">1 行に 1 つ、{{ PASTE_MAX }} 行まで
        <textarea v-model="text" rows="6" spellcheck="false" placeholder="特攻隊長&#10;推しの盾&#10;深夜組" />
      </label>
      <p v-if="parsed.over" class="small muted">{{ parsed.over }} 行は上限を超えたので追加しません</p>
      <button class="btn block" type="submit" :disabled="busy || !parsed.names.length"><Icon name="plus" size="sm" />{{ parsed.names.length }} 件を追加</button>
    </form>
  </details>
</template>

<style scoped>
.paste { margin-top: var(--space-2); }
.paste > summary { padding-block: 10px; margin-block: -10px; }
.paste[open] > summary { margin-bottom: 0; }
textarea { width: 100%; font: inherit; resize: vertical; }
</style>
