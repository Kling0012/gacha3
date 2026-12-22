<script setup lang="ts">
// 公開ページの枠（docs/design/mock の pubShell、2026-11-28）: 上のバー（ロゴ・使い方・アカウント）・本文（<main id="main">）・下の規約のリンク。
// - narrow: ログイン・アカウント作成などの 1 枚のカードを真ん中に置く（mock の .auth）
// - bare: 本文の幅を節ごとに持つ画面（ホーム）。main に幅を付けない
// - box: 参加者の側の画面（自分の景品）。ロゴを mock の brand('box')＝ボックスにする
// 見せる用の版（isSite）はサーバーを呼ばない。アカウントのメニューを出さず、アプリの画面へのリンクも出さない
import Icon from './Icon.vue'
import AccountMenu from './AccountMenu.vue'
import { sessionReady, user } from '../store/session.ts'
import { features } from '../store/features.ts'
import { isSite } from '../site/flag.ts'
import { useRoute } from 'vue-router'

const route = useRoute()
defineProps<{ narrow?: boolean; bare?: boolean; box?: boolean }>()
</script>

<template>
  <div class="pub">
    <header class="pub-top">
      <div class="wrap">
        <RouterLink v-if="box" class="logo" to="/me" aria-label="ボックス 自分の景品へ"><Icon name="box" size="lg" /><span>ボックス</span></RouterLink>
        <RouterLink v-else class="logo" to="/" aria-label="ガチャボックス ホームへ"><Icon name="gift" size="lg" /><span>ガチャボックス</span></RouterLink>
        <span class="od-fill" />
        <RouterLink class="btn quiet hide-sm" to="/guide">使い方</RouterLink>
        <AccountMenu v-if="user && !isSite" />
        <RouterLink v-else-if="sessionReady && !user && route.path !== '/login'" class="btn" to="/login">ログイン</RouterLink>
      </div>
    </header>
    <div v-if="$slots.aside" class="wrap pub-body">
      <slot name="aside" />
      <main id="main" tabindex="-1" :class="narrow ? 'auth' : bare ? 'pub-bare' : 'pub-page'"><slot /></main>
    </div>
    <main v-else id="main" tabindex="-1" :class="narrow ? 'auth' : bare ? 'pub-bare' : 'wrap pub-page'"><slot /></main>
    <footer class="wrap pub-foot muted">
      <nav aria-label="案内と規約">
        <ul class="foot-links">
          <li><RouterLink class="linkish" to="/guide">使い方ガイド</RouterLink></li>
          <template v-if="!isSite">
            <li><RouterLink class="linkish" to="/projects">公開中のイベント</RouterLink></li>
            <li><RouterLink class="linkish" to="/terms">利用規約</RouterLink></li>
            <li><RouterLink v-if="features.tokushoho" class="linkish" to="/legal/tokushoho">特定商取引法に基づく表記</RouterLink></li>
            <li><RouterLink class="linkish" to="/privacy">プライバシーポリシー</RouterLink></li>
          </template>
        </ul>
      </nav>
      <p>© ガチャボックス</p>
    </footer>
  </div>
</template>
