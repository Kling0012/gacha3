<script setup lang="ts">
// 特定商取引法に基づく表記（#378）。値が揃った設置だけ表示する（API が 404 の時は「見つかりません」の扱いと同じ空の画面）。
// 見た目は規約（Terms.vue）と同じ doc-grid。リンクはフッターとプランのページに、API が値を返す設置でだけ出す。
import { ref } from 'vue'
import PubShell from '../components/PubShell.vue'
import Icon from '../components/Icon.vue'
import LoadError from '../components/account/LoadError.vue'
import { tokushoho, type Tokushoho } from '../api/legal.ts'

const doc = ref<Tokushoho | null>(null)
const loadErr = ref<unknown>(null)
const loading = ref(true)
tokushoho().then((d) => { doc.value = d }).catch((e) => { loadErr.value = e }).finally(() => { loading.value = false })

const SECS = (d: Tokushoho) => [
  { h: '販売業者と運営責任者', p: [
    `販売業者: ${d.seller_name}`,
    `運営責任者: ${d.representative}`,
    d.address_disclose_on_request ? '住所と電話番号: お支払いの請求があれば遅滞なく開示します' : `住所: ${d.address}`,
    ...(d.address_disclose_on_request ? [] : [`電話番号: ${d.phone}`]),
    `メールアドレス: ${d.email}`,
    ...(d.hours ? [`お問い合わせの受付時間: ${d.hours}`] : []),
  ] },
  { h: '販売価格', p: [...d.prices.map((p) => p.price_label), '無料で使える機能は請求が発生しません'] },
  { h: 'お支払い方法とお支払いの時期', p: [`お支払い方法: ${d.payment_method}`, `お支払いの時期: ${d.payment_timing}`] },
  { h: '提供の時期', p: [d.delivery_timing] },
  { h: '解約について', p: [d.cancellation] },
  { h: '返金について', p: [d.refund] },
  { h: 'プランの変更', p: [d.plan_change] },
  { h: '動作環境', p: [d.environment] },
]
</script>

<template>
  <PubShell>
    <div v-if="doc" class="doc-grid">
      <nav class="card doc-toc" aria-label="目次">
        <p class="doc-toc-h">目次</p>
        <ol><li v-for="(s, i) in SECS(doc)" :key="s.h"><a :href="`#lg-${i}`">{{ s.h }}</a></li></ol>
      </nav>
      <article class="doc">
        <h1>特定商取引法に基づく表記</h1>
        <section v-for="(s, i) in SECS(doc)" :key="s.h" class="doc-sec"><h2 :id="`lg-${i}`" tabindex="-1">{{ i + 1 }}. {{ s.h }}</h2><p v-for="(t, k) in s.p" :key="k">{{ t }}</p></section>
        <p class="doc-sec"><RouterLink class="linkish up" to="/plan">プランへ</RouterLink></p>
      </article>
    </div>
    <template v-else>
      <header class="ph"><div class="ph-t"><h1>特定商取引法に基づく表記</h1></div></header>
      <p v-if="loading" class="empty"><Icon name="gift" class="i" aria-hidden="true" /></p>
      <LoadError v-else-if="loadErr" :error="loadErr" />
    </template>
  </PubShell>
</template>
