<script setup lang="ts">
// ホーム（2026-11-23 利用者・案 A）: 本物の回す画面が主役。横長の画面を基準に組む（利用者 17:00「縦画面を前提にするべきではない」）。
// 17:33「解説がなさすぎる」: 最初の画面に何のツールかを普通の文で 1〜2 行と、回す画面に番号つきの注釈。
// 各節は横に文の欄（機能名の見出しと 1〜2 行）。文の中身は domain/guide.ts の「できること」の範囲だけ。
// 画像は scripts/home-shots.mjs が mock の偽データで本物の画面を撮った物。スマホの縦の幅ではスマホの幅で撮った物に替える。
// ログイン済みで前回のプロジェクトがある人は、今までどおりそのダッシュボードへ移す
import Shot from '../components/home/Shot.vue'
import Icon from '../components/Icon.vue'
import { shots as S } from '../components/home/shots.ts'
import '../components/home/home.css'
import { registrationOpen, sessionReady, user } from '../store/session.ts'
import { computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import { isSite } from '../site/flag.ts'
const lastProject = localStorage.getItem('gacha3-last-project')
const router = useRouter()
watch(sessionReady, (r) => { if (r && user.value && lastProject) router.replace(`/p/${lastProject}`) }, { immediate: true })
const start = computed(() => isSite ? { to: '/guide', label: '使い方ガイド' } : user.value ? { to: lastProject ? `/p/${lastProject}` : '/p', label: `${user.value.username ?? user.value.email} のガチャ` } : { to: '/local', label: '登録なしで試す' })
// 1 画面の高さから、上の帯・文・余白を引いた残り
const HERO = 'var(--hm-hero-h)'
const SEC = 'var(--hm-sec-h)'
// 最初の画面で横に 2 つ並べる所と、節の画面の幅の上限（本文の最大幅 1280 から余白と文の欄を引く）
const WIDE = 'var(--hm-wide-w)'
const alt = {
  in: '回す画面の入力。メンバーにみるく姫、連数に 10000 と入れたところ',
  out: '10000 連の結果。景品ごとの個数にまとまり、受け取りリンクが出ている',
  pity: '天井の設定。1 回 11 連以上で SR 以上を確定、累計 50 連で残り全部を確定',
  people: 'メンバーの名簿。11 月の配信と誕生日配信の参加者が 1 つに並ぶ',
  receive: '受け取りページ。当たった景品の一覧と保存',
  discord: 'Discord の送り先。メンバーごとに個人チャンネルが紐づいている',
}
// 回す画面の注釈。位置は切り出した画像に対する %
const notesIn = [{ n: 1, t: '名前を入れる', s: { top: '25%', right: '4%' } }, { n: 2, t: '1 万連も 1 回で', s: { top: '73%', left: '5%' } }]
const notesOut = [{ n: 3, t: '景品ごとにまとまる', s: { top: '26.5%', left: '36%' } }, { n: 4, t: 'リンクを送るだけ', s: { top: '96%', right: '4%' } }]
const secs = [
  { id: 'pity', h: '天井', p: ['確定枠・n 連ごと・累計回数・累計 pt の 4 種類から選ぶ。', '景品を指定する型と、好きな景品を選べる交換型がある。コンプなら、当たりを全部 1 個ずつ 1 回で引ける。'] },
  { id: 'people', h: 'メンバーの名簿', p: ['いくつものプロジェクトの参加者を、1 つの名簿で管理する。', '空白や全角半角の違う名前も、検索で見つかる。1 回の値段を決めておけば、引いた連数から pt を自動で記録する。'] },
  { id: 'receive', h: '受け取りページ', p: ['参加者は短いリンクを開くだけで、当たった景品を保存できる。', 'ログインは任意。複数のリンクを 1 つのページにまとめ、個別に渡した景品も並べて見られる。'] },
  { id: 'discord', h: 'Discord の送り先', p: ['メンバーと個人チャンネルを紐づけると、抽選結果が自動で届く。', '1 人ずつ送る手間はいらない。複数のサーバーに対応している。'] },
] as const
const img = (id: string) => ({
  wide: { name: id, ...(S as Record<string, { w: number; h: number }>)[id] },
  narrow: { name: `${id}-sp`, ...(S as Record<string, { w: number; h: number }>)[`${id}Sp`] },
})
</script>

<template>
  <main id="main" class="hm home" tabindex="-1">
    <div class="first band a">
      <header class="top">
        <h1 class="brand"><svg class="mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="var(--color-primary)" /><path d="M8 13h16v11H8zM6 9h20v4H6zM16 9v15" fill="none" stroke="var(--color-on-primary)" stroke-width="2.5" stroke-linejoin="round" /></svg><span translate="no">ガチャボックス</span></h1>
        <nav class="links" aria-label="ホーム">
          <RouterLink class="wide-only" to="/guide">使い方ガイド</RouterLink>
          <template v-if="!isSite && !user">
            <RouterLink v-if="registrationOpen" class="wide-only" to="/signup">アカウントを作る</RouterLink>
            <RouterLink to="/login">ログイン</RouterLink>
          </template>
        </nav>
      </header>

      <div class="intro">
        <p class="lead">配信者のためのガチャツール。ガチャを作って抽選し、当たった景品は受け取りリンクで渡せる。</p>
        <RouterLink class="btn primary try" :class="{ wait: !sessionReady }" :to="start.to">{{ start.label }}<Icon name="chevron" /></RouterLink>
      </div>

      <section class="hero" aria-label="回す">
        <div class="col">
          <div class="hm-screen">
            <Shot class="wide-only" name="run-in" max-w="100vw" fit-h="var(--hm-fit)" :w="S.runIn.w" :h="S.runIn.h" :alt="alt.in" :max-h="HERO" sizes="(min-width: 600px) 46vw, 92vw" eager>
              <ol class="hm-notes"><li v-for="x in notesIn" :key="x.n" class="hm-note" :style="x.s"><b>{{ x.n }}</b>{{ x.t }}</li></ol>
            </Shot>
            <Shot class="narrow-only" name="run-sp-in" :w="S.runSpIn.w" :h="S.runSpIn.h" :alt="alt.in" max-h="9999px" sizes="92vw" eager>
              <ol class="hm-notes"><li v-for="x in notesIn" :key="x.n" class="hm-note" :style="x.s"><b>{{ x.n }}</b>{{ x.t }}</li></ol>
            </Shot>
            <div class="go"><RouterLink class="btn primary go-btn" :class="{ wait: !sessionReady }" :to="start.to" tabindex="-1" aria-hidden="true">はじめる</RouterLink></div>
          </div>
        </div>
        <div class="col">
          <div class="hm-screen">
            <Shot class="wide-only" name="run-out" max-w="100vw" fit-h="var(--hm-fit)" :w="S.runOut.w" :h="S.runOut.h" :alt="alt.out" :max-h="HERO" sizes="(min-width: 600px) 46vw, 92vw" eager>
              <ol class="hm-notes" start="3"><li v-for="x in notesOut" :key="x.n" class="hm-note" :style="x.s"><b>{{ x.n }}</b>{{ x.t }}</li></ol>
            </Shot>
            <Shot class="narrow-only" name="run-sp-out" :w="S.runSpOut.w" :h="S.runSpOut.h" :alt="alt.out" max-h="9999px" sizes="92vw">
              <ol class="hm-notes" start="3"><li v-for="x in notesOut" :key="x.n" class="hm-note" :style="x.s"><b>{{ x.n }}</b>{{ x.t }}</li></ol>
            </Shot>
          </div>
        </div>
      </section>
    </div>

    <section v-for="(x, i) in secs" :key="x.id" class="sec band" :class="i % 2 ? 'a' : 'b'" :aria-labelledby="`h-${x.id}`">
      <div class="txt">
        <h2 :id="`h-${x.id}`">{{ x.h }}</h2>
        <p v-for="t in x.p" :key="t">{{ t }}</p>
      </div>
      <div class="stage">
        <div class="hm-screen pic">
          <Shot class="wide-only" :name="img(x.id).wide.name" :w="img(x.id).wide.w" :h="img(x.id).wide.h" :alt="alt[x.id]" :max-h="SEC" :max-w="WIDE" :up="1.45" sizes="(min-width: 1100px) 848px, 80vw" />
          <Shot class="narrow-only" :name="img(x.id).narrow.name" :w="img(x.id).narrow.w" :h="img(x.id).narrow.h" :alt="alt[x.id]" max-h="9999px" max-w="calc(100vw - 56px)" sizes="92vw" />
        </div>
      </div>
    </section>

    <section class="end band b" aria-labelledby="h-end">
      <h2 id="h-end">はじめる</h2>
      <p v-if="isSite">使い方ガイドに、ガチャを作ってから景品を渡すまでの流れを順にまとめている。</p>
      <p v-else>アカウントなしで、すぐにガチャを作って抽選できる。作ったガチャとメンバーはこのブラウザに保存され、あとでアカウントへ引き継げる。</p>
      <div class="end-btns" :class="{ wait: !sessionReady }">
        <RouterLink class="btn primary big" :to="start.to">{{ start.label }}<Icon name="chevron" /></RouterLink>
        <template v-if="!isSite && !user">
          <RouterLink v-if="registrationOpen" class="btn" to="/signup">アカウントを作る</RouterLink>
          <RouterLink class="btn" to="/login">ログイン</RouterLink>
        </template>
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
/* 1 画面の高さの割り振り: 上の帯・文・余白を引いた残りを絵に使う */
.home { --hm-go-h: 72px; --hm-hero-h: calc(100svh - 196px); --hm-sec-h: calc(100svh - 232px);
  --hm-wide-w: min(calc(100vw - 80px), 848px);
  --hm-fit: min(calc(var(--hm-hero-h) - var(--hm-go-h)), calc((min(100vw, 1280px) - 160px) / 2.29), 520px);
  width: 100%; max-width: 1280px; margin: 0 auto; padding: max(var(--space-4), env(safe-area-inset-top)) var(--space-6) var(--space-8); display: grid; gap: clamp(48px, 8vw, 120px); }
.first { display: grid; gap: var(--space-3); }
.top { display: flex; align-items: center; justify-content: space-between; gap: var(--space-4); min-height: 48px; }
.brand { display: flex; align-items: center; gap: var(--space-3); font-weight: 800; font-size: var(--text-lg); white-space: nowrap; }
.mark { width: 32px; height: 32px; flex: none; }
.links { display: flex; gap: 0 var(--space-4); }
.links a { display: inline-flex; align-items: center; min-height: 44px; font-weight: 700; font-size: var(--text-sm); color: var(--color-foreground); }

.intro { display: flex; align-items: center; justify-content: space-between; gap: var(--space-4); }
.lead { font-size: var(--text-lg); line-height: 1.6; max-width: 40em; text-wrap: pretty; word-break: auto-phrase; }
.txt p, .end p { word-break: auto-phrase; }
.try { flex: none; gap: var(--space-2); padding: 0 var(--space-6); }

.hero { display: flex; justify-content: center; align-items: flex-start; gap: clamp(16px, 3vw, 40px); padding: var(--space-4); }
.col { flex: 0 1 auto; min-width: 0; display: grid; }
.go { padding: var(--space-2) var(--space-4) var(--space-3); }
.go-btn { width: 100%; min-height: 48px; font-size: var(--text-lg); }

.hm-screen { max-width: 100%; width: fit-content; }
.sec { display: grid; justify-items: center; align-content: center; gap: var(--space-4); text-align: center; }
.txt { display: grid; gap: var(--space-2); max-width: 52em; }
.stage { display: grid; place-items: center; width: min(100%, 880px); }
.txt h2 { font-size: var(--text-xl); }
.txt p { color: var(--color-muted-foreground); line-height: 1.7; }

.end { display: grid; gap: var(--space-3); justify-items: center; align-content: center; text-align: center; padding: var(--space-8) var(--space-4); }
.end h2 { font-size: var(--text-xl); }
.end p { color: var(--color-muted-foreground); max-width: 32em; }
/* 3 つのボタンの左右の端をそろえる: 上は 2 列ぶち抜き、下の 2 つは半分ずつ。下が 1 つだけの時もぶち抜き */
.end-btns { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-2); width: min(100%, 28rem); }
.end-btns .btn { width: 100%; }
.end-btns .big { grid-column: 1 / -1; gap: var(--space-4); padding: 0 var(--space-6); }
.end-btns > .btn:nth-child(2):last-child { grid-column: 1 / -1; }
/* 2 つが 1 行に入らない幅では縦に積む（3 つとも同じ幅） */
@media (max-width: 419px) { .end-btns { grid-template-columns: 1fr; } }

.foot { display: flex; flex-wrap: wrap; gap: var(--space-1) var(--space-4); border-top: 1px solid var(--color-border); padding-top: var(--space-4); }
.foot a { display: inline-flex; align-items: center; min-height: 44px; color: var(--color-muted-foreground); }
.wait { visibility: hidden; }
.narrow-only { display: none; }

/* 横長の画面: 最初の画面と各節をちょうど 1 画面の高さにして、節の区切りを画面の区切りに合わせる */
@media (min-width: 600px) and (min-height: 501px) {
  .home { padding-top: 0; padding-bottom: 0; gap: 0; }
  .first { min-height: 100svh; align-content: center; padding-top: var(--space-4); box-sizing: border-box; }
  .sec, .end { min-height: 100svh; box-sizing: border-box; }
}
/* 低い横長の画面（スマホの横向きなど）: 1 節 1 画面のまま、文を左・見本を右に並べて見本だけ縮める */
@media (min-width: 600px) and (max-height: 500px) {
  .first, .sec, .end { min-height: 100svh; box-sizing: border-box; }
  .home { gap: 0; padding-top: 0; padding-bottom: 0; }
  .first { padding-top: var(--space-2); }
  .home { --hm-wide-w: calc(100vw - 96px - 15em); }
  .sec { grid-template-columns: minmax(0, 1fr) auto; text-align: left; justify-items: stretch; align-items: center; gap: var(--space-6); }
  .sec .stage { width: auto; justify-self: end; }
  .txt { max-width: 24em; }
}
@media (max-height: 500px) {
  .home { --hm-go-h: 52px; --hm-hero-h: calc(100svh - 178px); --hm-sec-h: calc(100svh - 76px); }
  .first { gap: var(--space-2); }
  .top { min-height: 40px; }
  .lead { font-size: var(--text-sm); line-height: 1.5; }
  .try { min-height: 40px; }
  .hero { padding: var(--space-2); border-radius: 20px; }
  .go { padding: var(--space-1) var(--space-3) var(--space-2); }
  .go-btn { min-height: 40px; font-size: var(--text-md); }
  .txt h2 { font-size: var(--text-lg); }
  .txt p { font-size: var(--text-sm); line-height: 1.6; }
}
/* 狭い画面（スマホの縦向き）: スマホの幅で撮った絵に替え、縦に並べる。文は絵の上 */
@media (max-width: 599px) {
  .home { padding-inline: var(--space-4); --hm-sec-h: calc(100svh - 300px); }
  .links .wide-only, .first .wide-only, .sec .wide-only { display: none; }
  .first .narrow-only, .sec .narrow-only { display: block; }
  .intro { flex-direction: column; align-items: stretch; }
  .lead { font-size: var(--text-md); }
  .hero { flex-direction: column; align-items: stretch; padding: var(--space-3); }
  .hm-screen { width: auto; }
  .stage { width: auto; }
  .home { gap: 0; padding-bottom: 0; }
  .sec, .end { padding-block: var(--space-8); }
  .first { padding-bottom: var(--space-6); }
}
@media (min-width: 600px) and (max-width: 899px) { .links .wide-only { display: none; } }
</style>
