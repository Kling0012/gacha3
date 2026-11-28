<script setup lang="ts">
// 等級の札。既定は点と名前（.chip）。box はモック（2026-11-28）の枠つきの札（.rar、色は --tc）。lose はハズレの点線の札
defineProps<{ name: string | null | undefined; color: string | null | undefined; box?: boolean; lose?: boolean }>()
</script>

<template>
  <span v-if="box && lose" class="rar rar-lose">ハズレ</span>
  <span v-else-if="box && name" class="rar" :style="color ? { '--tc': color } : undefined">{{ name }}</span>
  <span v-else-if="box" class="rar rar-none">等級なし</span>
  <span v-else-if="name" class="chip" :style="{ '--c': color ?? undefined }">{{ name }}</span>
</template>
