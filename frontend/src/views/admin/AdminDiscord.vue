<script setup lang="ts">
// サイト管理のDiscord（super_admin だけ、2026-11-22）
import AdminTabs from '../../components/AdminTabs.vue'
import DiscordSecrets from '../../components/account/DiscordSecrets.vue'
</script>

<template>
  <main id="main" class="page has-nav" tabindex="-1">
    <header class="bar">
      <h1>Discord</h1>
    </header>
    <AdminTabs />
    <section class="section stack" aria-label="Discord">
      <DiscordSecrets />
    </section>
  </main>
</template>
