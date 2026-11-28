<script setup lang="ts">
// 運営のDiscord（super_admin だけ、2026-11-22）
import SettingsTabs from '../../components/SettingsTabs.vue'
import DiscordSecrets from '../../components/account/DiscordSecrets.vue'
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <SettingsTabs>
      <header class="ph">
        <div class="ph-t">
          <h1>Discord の管理</h1>
          <p class="ph-lead">サイト全体で使う Bot の状態と鍵です。</p>
        </div>
      </header>
      <DiscordSecrets />
    </SettingsTabs>
  </main>
</template>
