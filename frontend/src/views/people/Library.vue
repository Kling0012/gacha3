<script setup lang="ts">
// 景品ファイル（配信者全体の景品ライブラリ、2026-11-22）。どのプロジェクトのガチャからでも同じファイルを選べる。
import BackLink from '../../components/BackLink.vue'
import FilesTab from '../../components/account/FilesTab.vue'
</script>

<template>
  <main id="main" class="page wide" tabindex="-1">
    <header class="bar">
      <BackLink to="/p" label="プロジェクトへ" />
      <h1>景品ファイル</h1>
    </header>
    <FilesTab />
  </main>
</template>
