<script setup lang="ts">
import BackLink from '../../components/BackLink.vue'
import InviteManager from '../../components/account/InviteManager.vue'
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink to="/p" label="プロジェクトへ" />
      <h1>招待</h1>
    </header>
    <InviteManager />
  </main>
</template>
