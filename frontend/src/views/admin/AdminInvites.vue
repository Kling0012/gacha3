<script setup lang="ts">
// 運営の招待（super_admin だけ、2026-11-22）
import SettingsTabs from '../../components/SettingsTabs.vue'
import InviteManager from '../../components/account/InviteManager.vue'
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <SettingsTabs>
      <header class="ph">
        <div class="ph-t">
          <h1>招待</h1>
          <p class="ph-lead">招待リンクを作成して送ります。メールアドレスを入力すると、その人だけが使えます。</p>
        </div>
      </header>
      <InviteManager admin />
    </SettingsTabs>
  </main>
</template>
