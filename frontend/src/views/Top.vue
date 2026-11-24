<script setup lang="ts">
// ホーム（2026-11-24 利用者「協力者向けの概要ページの並びと書き方で HP を作り直す」）。
// 並び: 最初の画面 → できること → 困りごと → 主な機能 → すぐに試せる → 料金 → 締め。1 節 1 画面、白と灰の帯を交互に。
// 流れは ホーム → 使い方ガイド → お試し・ログイン（利用者 17:03）。だから主なボタンは使い方ガイドへ。
// 料金は BILLING_ENABLED の設置（GET /api/features の billing）だけ 3 つのプランを出す。それ以外は今と同じ「すべて無料」。
// ログイン済みで前回のプロジェクトがある人は、今までどおりそのダッシュボードへ移す
import HomeImg from '../components/home/HomeImg.vue'
import Shot from '../components/home/Shot.vue'
import Icon from '../components/Icon.vue'
import { shots as S } from '../components/home/shots.ts'
import '../components/home/home.css'
import { QUOTA_MB } from '../domain/guide.ts'
import { PLANS } from '../domain/plan.ts'
import { registrationOpen, sessionReady, user } from '../store/session.ts'
import { features as flags } from '../store/features.ts'
import { computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import { isSite } from '../site/flag.ts'

const lastProject = localStorage.getItem('gacha3-last-project')
const router = useRouter()
watch(sessionReady, (r) => { if (r && user.value && lastProject) router.replace(`/p/${lastProject}`) }, { immediate: true })
const start = computed(() => user.value ? { to: lastProject ? `/p/${lastProject}` : '/p', label: `${user.value.username ?? user.value.email} のガチャ` } : { to: '/local', label: '登録なしで試す' })
const billing = computed(() => flags.value.billing)

const steps = [
  { h: '作る', p: '景品と当たりやすさを決めてガチャを用意する。見本から始めることもできる。' },
  { h: '回す', p: '配信中に参加者の名前と回数を入力して抽選する。1 万回でも 1 回の操作で終わる。' },
  { h: '渡す', p: '当たった景品は受け取りリンクを送るだけ。Discord を使えば自動で届く。' },
  { h: '受け取る', p: '参加者はリンクを開いて景品を保存する。アカウントは不要。' },
]
const pains = [
  { h: '抽選に時間がかかる', p: '大量の回数を手作業や別のツールで回すと、配信の流れが止まる。' },
  { h: '景品を 1 人ずつ送る', p: '配信のあとに、メッセージやファイルの送信を人数分くり返す。' },
  { h: '記録の管理が大変', p: '誰がいくら使って何が当たったかを表計算で追い、間違いの修正も手作業になる。' },
]
const feats = [
  { id: 'pity', h: 'ガチャ作成', p: '当たりやすさや、一定の回数で必ず当たる天井を自由に決められる。', alt: '天井の設定 1 回 11 連以上で SR 以上を確定、累計 50 連で残り全部を確定' },
  { id: 'people', h: '参加者の名簿', p: 'いくつもの企画の参加者を 1 つの名簿で管理し、使った pt も自動で記録する。', alt: 'メンバーの名簿 複数の配信の参加者が 1 つに並ぶ' },
  { id: 'receive', h: '受け取りページ', p: '参加者はリンクを開くだけ。期限がなく、まとめて保存もできる。', alt: '受け取りページ 当たった景品の一覧と保存' },
  { id: 'discord', h: 'Discord 連携', p: '参加者ごとの個人チャンネルへ、抽選結果を自動で送る。', alt: 'Discord の送り先 参加者ごとの個人チャンネル' },
] as const
const sz = (id: string) => (S as Record<string, { w: number; h: number }>)[id]
const notesOut = [{ n: 1, t: '景品ごとにまとまる', s: { top: '26.5%', left: '36%' } }, { n: 2, t: 'リンクを送るだけ', s: { top: '96%', right: '4%' } }]
const altOut = '1 万連の抽選結果 景品ごとの個数がまとまり、受け取りリンクのコピーボタンがある'
const altLocal = '登録なしで使う画面 闇・デジタル・リアグ・役職・空のガチャの見本が並ぶ'
</script>

<template>
  <main id="main" class="hm home" tabindex="-1">
    <div class="first band a">
      <header class="top">
        <h1 class="brand"><svg class="mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="var(--color-primary)" /><path d="M8 13h16v11H8zM6 9h20v4H6zM16 9v15" fill="none" stroke="var(--color-on-primary)" stroke-width="2.5" stroke-linejoin="round" /></svg><span translate="no">ガチャボックス</span></h1>
        <nav class="links" aria-label="ホーム">
          <RouterLink class="wide-only" to="/guide">使い方ガイド</RouterLink>
          <template v-if="!user">
            <RouterLink v-if="registrationOpen && !isSite" class="wide-only" to="/signup">アカウント作成</RouterLink>
            <RouterLink to="/login">ログイン</RouterLink>
          </template>
          <RouterLink v-else :to="start.to">{{ start.label }}</RouterLink>
        </nav>
      </header>

      <section class="hero" aria-labelledby="h-hero">
        <div class="hero-txt">
          <h2 id="h-hero" class="catch">配信者のためのガチャツール</h2>
          <p class="desc">ライブ配信の景品付きガチャ企画を、作るところから景品を渡すところまで 1 か所で済ませる。</p>
          <div class="btns" :class="{ wait: !sessionReady }">
            <RouterLink class="btn primary big" to="/guide">使い方ガイド<Icon name="chevron" /></RouterLink>
            <RouterLink class="btn big" :to="start.to">{{ start.label }}</RouterLink>
          </div>
        </div>
        <div class="hm-screen hero-pic">
          <Shot class="wide-only" name="run-out" :w="S.runOut.w" :h="S.runOut.h" :alt="altOut" fit-h="var(--hm-hero-h)" max-w="var(--hm-half-w)" max-h="9999px" sizes="(min-width: 600px) 46vw, 92vw" eager>
            <ol class="hm-notes"><li v-for="x in notesOut" :key="x.n" class="hm-note" :style="x.s"><b>{{ x.n }}</b>{{ x.t }}</li></ol>
          </Shot>
          <Shot class="narrow-only" name="run-sp-out" :w="S.runSpOut.w" :h="S.runSpOut.h" :alt="altOut" max-h="9999px" sizes="92vw">
            <ol class="hm-notes"><li v-for="x in notesOut" :key="x.n" class="hm-note" :style="x.s"><b>{{ x.n }}</b>{{ x.t }}</li></ol>
          </Shot>
        </div>
      </section>
    </div>

    <section class="sec band b" aria-labelledby="h-what">
      <div class="head">
        <p class="kicker">できること</p>
        <h2 id="h-what">4 つの手順で企画が回る</h2>
      </div>
      <ol class="steps">
        <li v-for="(x, i) in steps" :key="x.h" class="card"><b class="no num" aria-hidden="true">{{ i + 1 }}</b><h3>{{ x.h }}</h3><p>{{ x.p }}</p></li>
      </ol>
    </section>

    <section class="sec band a" aria-labelledby="h-why">
      <div class="head">
        <p class="kicker">配信の困りごと</p>
        <h2 id="h-why">ガチャ企画の手間をツールが引き受ける</h2>
        <p class="lead">配信でガチャ企画を開くと、配信の外にも作業が広がる。</p>
      </div>
      <div class="pains">
        <div v-for="x in pains" :key="x.h" class="card"><h3>{{ x.h }}</h3><p>{{ x.p }}</p></div>
        <div class="card soft"><h3>ガチャボックスなら</h3><p>抽選・記録・受け取りが 1 か所でつながり、配信者は企画に集中できる。</p></div>
      </div>
    </section>

    <section class="sec band b" aria-labelledby="h-feat">
      <div class="head">
        <p class="kicker">主な機能</p>
        <h2 id="h-feat">配信者にも参加者にも使いやすく</h2>
      </div>
      <div class="feat">
        <figure v-for="x in feats" :key="x.id" class="card fig">
          <div class="pic"><HomeImg :name="x.id" :w="sz(x.id).w" :h="sz(x.id).h" :alt="x.alt" sizes="(min-width: 1100px) 300px, (min-width: 600px) 45vw, 92vw" /></div>
          <figcaption><h3>{{ x.h }}</h3><p>{{ x.p }}</p></figcaption>
        </figure>
      </div>
    </section>

    <section class="sec band a" aria-labelledby="h-try">
      <div class="try">
        <div class="head">
          <p class="kicker">すぐに試せる</p>
          <h2 id="h-try">アカウントなしで使い始められる</h2>
          <p class="lead">ガチャを作って抽選するところまで、登録なしで試せる。作ったガチャはブラウザに保存され、あとからアカウントへ引き継げる。</p>
          <div class="btns" :class="{ wait: !sessionReady }">
            <RouterLink class="btn primary big" :to="start.to">{{ start.label }}<Icon name="chevron" /></RouterLink>
          </div>
        </div>
        <div class="hm-screen try-pic">
          <Shot class="wide-only" name="local" :w="sz('local').w" :h="sz('local').h" :alt="altLocal" max-h="var(--hm-try-h)" max-w="var(--hm-half-w)" :up="1.2" sizes="(min-width: 600px) 46vw, 92vw" />
          <Shot class="narrow-only" name="local-sp" :w="sz('localSp').w" :h="sz('localSp').h" :alt="altLocal" max-h="9999px" sizes="92vw" />
        </div>
      </div>
    </section>

    <section class="sec band b" :class="{ solo: !billing }" aria-labelledby="h-price">
      <div class="head">
        <p class="kicker">料金</p>
        <h2 v-if="billing" id="h-price">こだわる人には有料プラン</h2>
        <h2 v-else id="h-price">今ある機能はすべて無料</h2>
        <p class="lead">配信者の画面に広告は出さない。</p>
      </div>
      <div v-if="billing" class="plans">
        <div v-for="p in PLANS" :key="p.tier" class="card plan" :class="{ hi: p.tier === 500 }">
          <h3>{{ p.name }}</h3><p class="price num">{{ p.price }}</p>
          <ul><li v-for="t in p.items" :key="t">{{ t }}</li></ul>
        </div>
      </div>
      <div v-else class="plans one">
        <div class="card plan">
          <h3>無料</h3><p class="price num">0 円</p>
          <ul><li>ガチャの作成と抽選</li><li>参加者の名簿と pt の記録</li><li>受け取りページ</li><li>Discord 連携</li><li>景品ファイルの容量 {{ QUOTA_MB }}MB</li></ul>
        </div>
      </div>
    </section>

    <section class="end band a" aria-labelledby="h-end">
      <h2 id="h-end">まずは使い方から</h2>
      <p>ガチャを作って回し、景品を渡すまでの手順を画面で確認できる。</p>
      <div class="end-btns">
        <RouterLink class="btn primary big" to="/guide">使い方ガイド<Icon name="chevron" /></RouterLink>
      </div>
    </section>

    <footer class="foot small">
      <RouterLink to="/guide">使い方ガイド</RouterLink>
      <template v-if="!isSite">
        <RouterLink to="/projects">公開中のプロジェクト</RouterLink>
        <RouterLink to="/terms">利用規約</RouterLink>
        <RouterLink to="/privacy">プライバシーポリシー</RouterLink>
      </template>
    </footer>
  </main>
</template>

<style scoped>
/* 間隔は 5 段: 8・16・24・40・64。節どうしは帯で分ける */
.home { --g1: 8px; --g2: 16px; --g3: 24px; --g4: 40px; --g5: 64px;
  --hm-hero-h: min(calc(100svh - 160px), 620px); --hm-try-h: calc(100svh - 160px);
  --hm-half-w: calc((min(100vw, 1280px) - 2 * var(--g3) - var(--g4)) / 2);
  width: 100%; max-width: 1280px; margin: 0 auto; padding: 0 var(--g3); display: grid; gap: 0; }
.band { background: var(--hm-bg); box-shadow: 0 0 0 100vmax var(--hm-bg); clip-path: inset(0 -100vmax); }
.band.a { --hm-bg: var(--color-background); }
.band.b { --hm-bg: var(--hm-band); }

.first { display: grid; grid-template-rows: auto 1fr; gap: var(--g2); padding-top: max(var(--g1), env(safe-area-inset-top)); padding-bottom: var(--g4); }
.top { display: flex; align-items: center; justify-content: space-between; gap: var(--g3); min-height: 48px; }
.brand { display: flex; align-items: center; gap: var(--g2); font-weight: 800; font-size: var(--text-lg); white-space: nowrap; }
.mark { width: 32px; height: 32px; flex: none; }
.links { display: flex; gap: 0 var(--g3); min-width: 0; }
.links a { display: inline-flex; align-items: center; min-height: 44px; font-weight: 700; font-size: var(--text-sm); color: var(--color-foreground); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.hero { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: var(--g4); }
.catch { font-size: clamp(32px, 4.2vw, 52px); font-weight: 800; line-height: 1.3; word-break: auto-phrase; text-wrap: balance; }
.desc { margin-top: var(--g2); color: var(--color-muted-foreground); font-size: var(--text-lg); line-height: 1.7; max-width: 30em; word-break: auto-phrase; }
.btns { display: flex; flex-wrap: wrap; gap: var(--g2); margin-top: var(--g3); }
.btns .big { width: auto; min-width: 12rem; min-height: 52px; gap: var(--g1); padding: 0 var(--g3); font-size: var(--text-md); }
.end-btns .big { min-height: 52px; gap: var(--g1); font-size: var(--text-md); }
.hero-pic, .try-pic { justify-self: center; }

.hm-screen { max-width: 100%; width: fit-content; }
.sec { display: grid; align-content: center; gap: var(--g3); padding-block: var(--g4); }
.head { display: grid; gap: var(--g1); }
.kicker { color: color-mix(in oklab, var(--color-primary) 72%, var(--color-foreground)); font-weight: 700; font-size: var(--text-sm); }
.head h2 { font-size: clamp(24px, 2.6vw, 34px); line-height: 1.35; word-break: auto-phrase; text-wrap: balance; }
.lead { color: var(--color-muted-foreground); line-height: 1.7; max-width: 46em; word-break: auto-phrase; }
.card { background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); padding: var(--g3); }
.card h3 { font-size: var(--text-lg); }
.card p { margin-top: 4px; color: var(--color-muted-foreground); line-height: 1.6; word-break: auto-phrase; }

.steps { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--g2); margin: 0; padding: 0; list-style: none; }
.no { display: grid; place-items: center; width: 32px; height: 32px; margin-bottom: var(--g2); border-radius: 50%; background: var(--color-primary); color: var(--color-on-primary); }

.pains { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--g2); }
.soft { background: color-mix(in oklab, var(--color-primary) 9%, var(--color-card)); border-color: color-mix(in oklab, var(--color-primary) 30%, var(--color-border)); }
.soft p { color: var(--color-foreground); }

.feat { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--g2); }
.fig { margin: 0; padding: 0; overflow: hidden; display: flex; flex-direction: column; }
.pic { aspect-ratio: 4 / 3; padding: var(--g1); background: var(--hm-face); display: grid; place-items: center; overflow: hidden; }
.pic :deep(picture) { width: 100%; height: 100%; }
.pic :deep(img) { object-fit: contain; border-radius: 6px; }
.fig figcaption { padding: var(--g2); }

.try { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: var(--g4); }

.plans { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--g2); }
.plans.one { grid-template-columns: minmax(0, 1fr); }
.solo { grid-template-columns: minmax(0, 1fr) minmax(0, 24rem); align-items: center; column-gap: var(--g5); }
.plan.hi { border-color: var(--color-primary); box-shadow: 0 0 0 1px var(--color-primary) inset; }
.price { font-size: 28px; font-weight: 800; color: var(--color-foreground) !important; margin: 4px 0 var(--g1) !important; }
.plan ul { margin: 0; padding-left: 1.1em; list-style: disc; color: var(--color-muted-foreground); line-height: 1.8; }

.end { display: grid; gap: var(--g2); justify-items: center; text-align: center; padding-block: var(--g5); }
.end h2 { font-size: var(--text-xl); }
.end p { color: var(--color-muted-foreground); max-width: 32em; line-height: 1.6; word-break: auto-phrase; }
.end-btns { display: grid; width: min(100%, 22rem); margin-top: var(--g1); }
.end-btns .btn { width: 100%; }

.foot { display: flex; flex-wrap: wrap; gap: 0 var(--g3); padding-block: var(--g1); }
.foot a { display: inline-flex; align-items: center; min-height: 44px; color: var(--color-muted-foreground); }
.wait { visibility: hidden; }
.narrow-only { display: none; }

/* 横長の画面とタブレット縦: 最初の画面と各節を 1 画面の高さに */
@media (min-width: 600px) and (min-height: 501px) {
  .first, .sec { min-height: 100svh; box-sizing: border-box; }
}
/* 高さの低い PC（1280×720 など）: 詰める */
@media (min-width: 600px) and (max-height: 760px) and (min-height: 501px) {
  .sec { gap: var(--g2); }
  .card { padding: var(--g2); }
  .no { margin-bottom: var(--g1); }
}
/* タブレット */
@media (max-width: 1099px) {
  .feat { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .steps { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 1099px) and (min-width: 600px) and (min-height: 501px) {
  .feat .pic { aspect-ratio: 16 / 9; }
}
/* タブレット縦: 最初の画面とお試しを縦に */
@media (max-width: 899px) and (min-width: 600px) and (min-height: 501px) {
  .hero, .try { grid-template-columns: minmax(0, 1fr); }
  .home { --hm-hero-h: min(calc(100svh - 460px), 640px); --hm-try-h: calc(100svh - 520px); --hm-half-w: calc(100vw - 2 * var(--g3)); }
  .plans { grid-template-columns: 1fr; }
  .solo { grid-template-columns: minmax(0, 1fr); }
}
/* 低い横長（スマホの横向き）: 1 節 1 画面のまま詰める */
@media (min-width: 600px) and (max-height: 500px) {
  .first, .sec { min-height: 100svh; box-sizing: border-box; }
  .home { --g4: 16px; --hm-hero-h: calc(100svh - 80px); --hm-try-h: calc(100svh - 34px); }
  .first { gap: var(--g1); padding-bottom: var(--g2); }
  .top { min-height: 40px; }
  .catch { font-size: var(--text-xl); }
  .desc { font-size: var(--text-sm); margin-top: var(--g1); }
  .btns { margin-top: var(--g2); gap: var(--g1); }
  .btns .big, .end-btns .big { min-height: 44px; }
  .sec { gap: var(--g2); }
  .head h2 { font-size: var(--text-lg); }
  .kicker, .lead, .card p { font-size: var(--text-sm); }
  .card { padding: var(--g2); }
  .card h3 { font-size: var(--text-md); }
  .steps, .feat { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .pains { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .no { width: 24px; height: 24px; margin-bottom: 4px; font-size: var(--text-sm); }
  .pic { aspect-ratio: 4 / 3; padding: 4px; }
  .fig figcaption { padding: var(--g1); }
  .fig figcaption p { display: none; }
  .plan ul { line-height: 1.5; font-size: var(--text-sm); }
  .price { font-size: var(--text-xl); }
  .end { padding-block: var(--g4); }
}
/* スマホの縦向き: スマホの幅で撮った絵に替え、縦に並べる */
@media (max-width: 599px) {
  .home { padding-inline: var(--g2); }
  .links .wide-only, .wide-only { display: none; }
  .narrow-only { display: block; }
  .hero, .try { grid-template-columns: minmax(0, 1fr); }
  .btns .btn { flex: 1 1 100%; width: 100%; }
  .steps, .pains, .feat, .plans, .solo { grid-template-columns: minmax(0, 1fr); }
  .pic { aspect-ratio: auto; }
  .hm-screen { width: auto; }
  .hero-pic, .try-pic { justify-self: stretch; }
  .end { padding-block: var(--g4); }
}
</style>
