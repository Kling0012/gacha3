<script setup lang="ts">
// ホーム（docs/design/mock の viewTop、2026-11-28 の新しいデザイン）。
// 並び: 最初の画面（試す・ログイン）→ 配信運営の課題 → 主な機能 → 容量を使わない景品 → 3 ステップ・登録せずに試す → 料金。上と下は公開ページの枠（PubShell）。
// 料金は BILLING_ENABLED の設置（GET /api/features の billing）だけ 3 つのプランを出す。それ以外は今と同じ「すべて無料」。
// ログイン済みの人はルートの振り分けでイベント一覧へ移る（router.ts）。ここに来るのは未ログインか、開いたままログインした時
import HomeImg from '../components/home/HomeImg.vue'
import Icon from '../components/Icon.vue'
import Rarity from '../components/Rarity.vue'
import PubShell from '../components/PubShell.vue'
import { shots as S } from '../components/home/shots.ts'
import { QUOTA_LABEL } from '../domain/guide.ts'
import { PLANS } from '../domain/plan.ts'
import { RARITY_PRESETS } from '../domain/tags.ts'
import { registrationOpen, sessionReady, user } from '../store/session.ts'
import { features as flags } from '../store/features.ts'
import { computed } from 'vue'
import { isSite } from '../site/flag.ts'
import { signedInHome } from '../domain/mode.ts'

const start = computed(() => user.value ? { to: signedInHome(user.value, flags.value.billing), label: `${user.value.username ?? user.value.email} のガチャ` } : { to: '/local', label: '登録せずに試用' })
const billing = computed(() => flags.value.billing)

const pains = [
  { h: '抽選に時間がかかる', p: '大量の回数を手作業や別のツールで実行すると、配信の流れが止まります。' },
  { h: '記録管理の負担', p: '誰がいくら使って何が当たったかを表計算で追い、間違いの修正も手作業になります。' },
  { h: '景品を 1 人ずつ送る', p: '配信のあとに、メッセージやファイルの送信を人数分繰り返します。', fix: 'ファイルを置いておけば、送る作業はいりません' },
]
const steps = [
  { h: '作成する', p: '景品のファイルをアップロードし、景品と排出率を設定してガチャを用意します。闇ガチャやデジタルなどのプリセットから始めることもできます。' },
  { h: 'ガチャ実行', p: '配信中に参加者の名前と回数を入力して抽選します。1 万回でも 1 回の操作で終わります。' },
  { h: '渡す', p: '当たったファイルは受け取りページに並びます。リンクを送るだけです。Discord を使えば自動で届きます。' },
]
const textEx = [
  { icon: 'copy', t: '肩書き「推しの盾」' }, { icon: 'copy', t: 'シリアルコード' }, { icon: 'copy', t: 'お礼のメッセージ' }, { icon: 'link', t: '共有リンク・大きな動画も' },
] as const
// 天井の見本の等級の色は、ガチャを作る時の既定の等級と同じ
const rc = (n: string) => RARITY_PRESETS.find((r) => r.name === n)?.color
</script>

<template>
  <PubShell bare>
    <div class="home">
      <section class="wrap hero" aria-labelledby="h-hero">
        <div class="od-stack hero-t">
          <p class="kicker">配信者のためのガチャツール</p>
          <h1 id="h-hero" tabindex="-1">景品のファイルを<wbr>置いておけば、<wbr>当たった人が<wbr>自分で受け取る。</h1>
          <p class="lead">ボイスや画像を先にアップロードしておくだけです。抽選すると、当たった人ごとの受け取りページにファイルが並び、リンクを送れば配り終わります。</p>
          <div class="od-cluster cta" :class="{ wait: !sessionReady }">
            <RouterLink class="btn primary big" :to="start.to">{{ start.label }}</RouterLink>
            <template v-if="!user">
              <RouterLink class="btn big" to="/login">ログイン</RouterLink>
              <RouterLink v-if="registrationOpen && !isSite" class="btn quiet" to="/signup">アカウント作成</RouterLink>
            </template>
          </div>
          <p class="small muted">{{ billing ? 'アカウントなしで使い始められます。' : '今ある機能はすべて無料です。アカウントなしで使い始められます。' }}</p>
        </div>
        <figure class="flow" aria-hidden="true">
          <div class="flow-step">
            <span class="flow-ic"><Icon name="upload" size="xxl" :sw="1" /></span>
            <span class="flow-t">ファイルを置く</span>
          </div>
          <span class="flow-ar"><Icon name="arrowDown" size="xl" :sw="1.5" /></span>
          <div class="flow-step">
            <span class="flow-ic"><Icon name="gift" size="xxl" :sw="1" /></span>
            <span class="flow-t">抽選する</span>
          </div>
          <span class="flow-ar"><Icon name="arrowDown" size="xl" :sw="1.5" /></span>
          <div class="flow-step flow-main">
            <span class="flow-ic"><Icon name="user" size="xxl" :sw="1" /></span>
            <span class="flow-tx">
              <span class="flow-t">当たった人が受け取る</span>
              <span class="flow-each"><Icon v-for="n in 3" :key="n" name="pageUser" size="xxl" :sw="1" /></span>
            </span>
          </div>
        </figure>
      </section>

      <section class="wrap sec" aria-labelledby="pain-h">
        <h2 id="pain-h">配信運営の課題</h2>
        <ul class="grid3">
          <li v-for="x in pains" :key="x.h" class="card card-b od-stack">
            <h3 class="row-title">{{ x.h }}</h3>
            <p class="muted">{{ x.p }}</p>
            <p v-if="x.fix" class="small pain-fix"><Icon name="check" size="sm" />{{ x.fix }}</p>
          </li>
        </ul>
      </section>

      <section class="wrap sec" aria-labelledby="feat-h">
        <h2 id="feat-h">主な機能</h2>
        <ul class="grid3">
          <li class="card feat">
            <div class="feat-p"><HomeImg name="receive" :w="S.receive.w" :h="S.receive.h" alt="受け取りページ 当たった景品の一覧と保存" sizes="(min-width: 768px) 360px, 92vw" /></div>
            <div class="feat-t"><h3>ファイルを置いておくだけで配れる</h3><p class="muted">一度アップロードしたファイルは、どのガチャの景品にも使えます。参加者はリンクを開いて保存するだけです。期限がなく、一括保存もできます。</p></div>
          </li>
          <li class="card feat">
            <div class="pity-demo" aria-hidden="true">
              <ul class="od-stack">
                <li><Rarity name="SR" :color="rc('SR')" box /><span>11 連ごとに SR 以上が 1 つ</span></li>
                <li><Rarity name="SSR" :color="rc('SSR')" box /><span>累計 50 回で SSR を確定</span></li>
              </ul>
            </div>
            <div class="feat-t"><h3>排出率と天井</h3><p class="muted">排出率や、一定の回数で必ず当たる天井を自由に設定できます。</p></div>
          </li>
          <li class="card feat">
            <div class="feat-p"><HomeImg name="people" :w="S.people.w" :h="S.people.h" alt="メンバーの名簿 複数の配信の参加者が 1 つに並ぶ" sizes="(min-width: 768px) 360px, 92vw" /></div>
            <div class="feat-t"><h3>参加者の名簿</h3><p class="muted">いくつものイベントの参加者を 1 つの名簿で管理し、使った pt も自動で記録します。</p></div>
          </li>
        </ul>
      </section>

      <section class="wrap" aria-labelledby="free-h">
        <div class="card card-b text-band">
          <div class="od-stack">
            <p class="kicker">容量 0 · 数の上限なし</p>
            <h2 id="free-h">容量を気にせず配れる</h2>
            <!-- 「どのプランでも」はプランのある設置だけ。無料だけの設置では料金の節に「すべて無料」と出るため -->
            <p class="muted">肩書き・シリアルコード・メッセージなどの文字の景品に加えて、Google ドライブや Dropbox の共有リンクもそのまま景品にできます。どれも容量を使わないので、{{ billing ? 'どのプランでも' : '' }}いくつでも配れます。当たった人は受け取りページでコピーするか、「開く」を押すだけです。</p>
            <p class="small"><b>大きな動画も配れますか？</b> クラウドストレージに置いて、共有リンクを景品にすれば配れます。</p>
          </div>
          <ul class="text-ex" aria-label="容量を使わない景品の例">
            <li v-for="x in textEx" :key="x.t"><Icon :name="x.icon" size="sm" /><span>{{ x.t }}</span></li>
          </ul>
        </div>
      </section>

      <section class="wrap sec" aria-labelledby="steps-h">
        <h2 id="steps-h">3 ステップで運用</h2>
        <ol class="grid3">
          <li v-for="(x, i) in steps" :key="x.h" class="card card-b od-stack"><span class="step-big num" aria-hidden="true">{{ i + 1 }}</span><h3 class="row-title">{{ x.h }}</h3><p class="muted">{{ x.p }}</p></li>
        </ol>
        <div class="card card-b od-row try" :class="{ wait: !sessionReady }">
          <div class="od-fill try-t"><p class="row-title">{{ user ? 'ガチャを開く' : '登録せずに試用する' }}</p><p class="muted small">ガチャを作成して抽選するところまで、登録なしで試用できます。</p></div>
          <RouterLink class="btn" :to="start.to">{{ start.label }}<Icon name="chevron" size="sm" /></RouterLink>
        </div>
      </section>

      <section class="wrap sec" aria-labelledby="price-h">
        <div class="od-stack price-t">
          <p class="kicker">料金</p>
          <h2 v-if="billing" id="price-h">こだわる人には有料プラン</h2>
          <h2 v-else id="price-h">今ある機能はすべて無料</h2>
          <p class="muted">配信者の画面に広告は出しません。</p>
        </div>
        <ul v-if="billing" class="grid3">
          <li v-for="p in PLANS" :key="p.tier" class="card card-b od-stack plan" :class="{ hi: p.tier === 500 }">
            <h3 class="row-title">{{ p.name }}</h3><p class="price num">{{ p.price }}</p>
            <ul class="plan-i"><li v-for="t in p.items" :key="t">{{ t }}</li></ul>
          </li>
        </ul>
        <ul v-else class="grid3">
          <li class="card card-b od-stack plan">
            <h3 class="row-title">無料</h3><p class="price num">0 円</p>
            <ul class="plan-i"><li>ガチャの作成と抽選</li><li>参加者の名簿と pt の記録</li><li>受け取りページ</li><li>Discord 連携</li><li>景品ファイルの容量 {{ QUOTA_LABEL }}</li></ul>
          </li>
        </ul>
      </section>
    </div>
  </PubShell>
</template>

<style scoped>
/* 間隔は 5 段: 8・16・24・40・64（画面の大きさに比例）。節の上下の余白は public.css の .sec・.hero */
.home { --g1: clamp(4px, calc(4px + 4 * var(--fl-t)), 8px); --g2: clamp(10px, calc(10px + 6 * var(--fl-t)), 16px); --g3: clamp(16px, calc(16px + 8 * var(--fl-t)), 24px); --g4: clamp(16px, calc(16px + 24 * var(--fl-t)), 40px); --g5: clamp(32px, calc(32px + 32 * var(--fl-t)), 64px);
  display: grid; padding-bottom: var(--g5); }
.hero-t { --od-gap: var(--g2); }
.price-t h2 { font-size: var(--text-2xl); line-height: 1.35; }
.text-band .od-stack { --od-gap: var(--g1); }
.try { flex-wrap: wrap; --od-gap: var(--g2); }
.try-t { flex-basis: 240px; }
.plan.hi { border-color: var(--color-primary); box-shadow: 0 0 0 1px var(--color-primary) inset; }
.price { font-size: var(--text-xl); font-weight: 700; }
.plan-i { padding-left: 1.1em; list-style: disc; color: var(--color-muted-foreground); line-height: 1.8; }
.wait { visibility: hidden; }
@media (max-width: 599px) { .cta .btn { flex: 1 1 100%; } }
</style>
