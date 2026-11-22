<script setup lang="ts">
// サイト管理の招待（super_admin だけ、2026-11-22）
import AdminTabs from '../../components/AdminTabs.vue'
import InviteManager from '../../components/account/InviteManager.vue'
</script>

<template>
  <main id="main" class="page has-nav" tabindex="-1">
    <header class="bar">
      <h1>招待</h1>
    </header>
    <AdminTabs />
    <section class="section stack" aria-label="招待">
      <InviteManager admin />
    </section>
  </main>
</template>
