<script setup lang="ts">
// 使い方ガイド（2026-11-24 利用者「今のホームページは最初の使い方ガイド的なもので良さそう」）。
// 旧ホームの見せ方（1 節 1 画面・白と灰の帯・本物の画面の見本・回す画面の番号つきの注釈）に、旧ガイドの手順の文をまとめた。
// 流れは ホーム → このガイド → お試し・ログイン（利用者 17:03）。末尾にお試しとログインのボタンを置く。
// 書くのは master にある機能だけ。容量の数字は domain/guide.ts（config.py と照らし合わせ済み）から出す。
import Shot from '../components/home/Shot.vue'
import Icon from '../components/Icon.vue'
import { shots as S } from '../components/home/shots.ts'
import '../components/home/home.css'
import { FILE_MAX_MB, QUOTA_MB } from '../domain/guide.ts'
import { sessionReady, user } from '../store/session.ts'
import { computed } from 'vue'
import { features } from '../store/features.ts'
import { signedInHome } from '../domain/mode.ts'

const start = computed(() => user.value ? { to: signedInHome(user.value, features.value.billing), label: `${user.value.username ?? user.value.email} のガチャ` } : { to: '/local', label: '登録なしで試す' })

const toc = [
  ['give', '景品の渡し方'], ['make', 'ガチャを作る'], ['run', '回す'], ['members', 'メンバーと pt'],
  ['receive', '受け取りリンク'], ['discord', 'Discord'], ['local', '端末だけで使う'],
] as const
// ハッシュの履歴（mock のデモ）でも動くよう、URL のハッシュは使わずにその節へ移る。
// 全体の scroll-padding（アプリの上の帯の分）は効かせず、節の上端を画面の上端に合わせる（1 節 1 画面）
function jump(id: string) {
  const el = document.getElementById(id)
  if (!el) return
  window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY })
  el.querySelector('h2')?.focus({ preventScroll: true })
}

const alt = {
  in: '回す画面の入力 メンバーにみるく姫、連数に 10000 と入れたところ',
  out: '10000 連の結果 景品ごとの個数にまとまり、受け取りリンクが出ている',
  pity: '天井の設定 1 回 11 連以上で SR 以上を確定、累計 50 連で残り全部を確定',
  people: 'メンバーの名簿 11 月の配信と誕生日配信の参加者が 1 つに並ぶ',
  receive: '受け取りページ 当たった景品の一覧と保存',
  discord: 'Discord の送り先 メンバーごとに個人チャンネルが紐づいている',
  local: '登録なしで使う画面 闇・デジタル・リアグ・役職・空のガチャの見本が並ぶ',
}
// 回す画面の注釈。位置は切り出した画像に対する %
const notesIn = [{ n: 1, t: '名前を入れる', s: { top: '25%', right: '4%' } }, { n: 2, t: '1 万連も 1 回で', s: { top: '73%', left: '5%' } }]
const notesOut = [{ n: 3, t: '景品ごとにまとまる', s: { top: '26.5%', left: '36%' } }, { n: 4, t: 'リンクを送るだけ', s: { top: '96%', right: '4%' } }]

type Sec = { id: 'make' | 'members' | 'receive' | 'discord' | 'local'; img: 'pity' | 'people' | 'receive' | 'discord' | 'local'; h: string; ol?: string[]; ul?: string[]; note?: string }
const secs: Sec[] = [
  { id: 'make', img: 'pity', h: 'ガチャを作る', ol: [
    'プロジェクト一覧の「新しいプロジェクト」でプロジェクトを作る。配信の企画ごとに 1 つが目安。',
    'ガチャ設定でガチャを作る。前に作ったガチャの「複製」からも作れる。',
    'ガチャの中身で景品を追加し、レアリティごとの確率を決める。確率は固定 % と重みから選べる。',
    '必要なら天井・在庫・配ポス特典・排出率の公開を設定する。細かい設定は畳んであり、触らなければそのまま回せる。',
  ], note: '天井は確定枠・n 連ごと・累計回数・累計 pt の 4 種類。景品を指定する型と、好きな景品を選べる交換型がある。' },
  { id: 'members', img: 'people', h: 'メンバーと pt', ul: [
    'メンバーは全部のプロジェクトで共通の名簿。名前の空白や全角半角が違っても検索で見つかる。',
    '同じ名前のメンバーは作れない。',
    'ガチャの中身で 1 回の pt を設定すると、連数から使った pt を記録する。まとめ買いの値段も設定できる。',
    '値段をあとで変えても、前に引いた記録は変わらない。メンバーの詳細で引いた pt の合計を見られる。',
  ] },
  { id: 'receive', img: 'receive', h: '受け取りリンク', ul: [
    '受け取りリンクは参加者ごとに 1 本。プロジェクトの参加者の詳細にある「リンクをコピー」でも取れる。',
    '参加者はログインなしで受け取りページを開ける。',
    '参加者がアカウントを作成すると、自分の景品の画面で複数の配信者の受け取りリンクを追加して 1 つのページで見られる。',
  ] },
  { id: 'discord', img: 'discord', h: 'Discord', ol: [
    'Discord の画面で「Bot をサーバーに招待」から、特典配布用のサーバーに Bot を招待する。サーバーは複数追加できる。',
    '個人チャンネルのあるカテゴリを選び、送り先の一覧に表示するカテゴリとチャンネルの作成先を決める。',
    '送り先でメンバーと個人チャンネルを紐づける。メンバーを作るときにも設定できる。「テスト」で 1 通送って確かめられる。',
    '紐づいたメンバーが引くと、結果がそのチャンネルに自動で送られる。',
  ], note: 'サイトに Bot が設定されていない間は「準備中です」と表示される。' },
  { id: 'local', img: 'local', h: '端末だけで使う', ul: [
    '「登録なしで試す」で作ったガチャは、このブラウザの中だけに保存される。サーバーには送らない。',
    '見本のガチャから始められる。別の端末へ移すときは「書き出し」と「読み込み」を使う。',
    'アカウントを作成すると、ガチャとメンバーをそのまま引き継げる。',
  ] },
]
const img = (id: string) => ({
  wide: { name: id, ...(S as Record<string, { w: number; h: number }>)[id] },
  narrow: { name: `${id}-sp`, ...(S as Record<string, { w: number; h: number }>)[`${id}Sp`] },
})
</script>

<template>
  <main id="main" class="hm gd" tabindex="-1">
    <div class="first band a">
      <header class="top">
        <RouterLink class="brand" to="/"><svg class="mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="var(--color-primary)" /><path d="M8 13h16v11H8zM6 9h20v4H6zM16 9v15" fill="none" stroke="var(--color-on-primary)" stroke-width="2.5" stroke-linejoin="round" /></svg><span translate="no">ガチャボックス</span></RouterLink>
        <nav class="links" aria-label="ガイド">
          <RouterLink to="/">ホーム</RouterLink>
          <RouterLink v-if="!user" to="/login">ログイン</RouterLink>
        </nav>
      </header>
      <div class="cover">
        <h1 tabindex="-1">使い方ガイド</h1>
        <p class="lead">ガチャを作って回し、当たった景品を受け取りリンクで渡すまでの手順</p>
        <nav class="toc" aria-label="目次">
          <ol><li v-for="([id, t], i) in toc" :key="id"><a :href="`#${id}`" @click.prevent="jump(id)"><b class="num">{{ i + 1 }}</b>{{ t }}</a></li></ol>
        </nav>
      </div>
    </div>

    <section id="give" class="sec band b" aria-labelledby="h-give">
      <div class="txt">
        <h2 tabindex="-1" id="h-give">景品の渡し方</h2>
        <p>景品はファイルかテキストのどちらかで渡す。リアグもデジタルも手順は同じ。ここから先の流れはどちらも同じ。</p>
      </div>
      <div class="ways">
        <section class="way" aria-labelledby="h-file">
          <h3 id="h-file">ファイルで渡す</h3>
          <ol>
            <li>景品ファイルの画面で「追加」からファイルをアップロードする。</li>
            <li>ガチャの中身で、景品にそのファイルを設定する。</li>
          </ol>
          <dl class="lim">
            <div><dt>1 ファイル</dt><dd class="num">{{ FILE_MAX_MB }}MB まで</dd></div>
            <div><dt>配信者 1 人の合計</dt><dd class="num">{{ QUOTA_MB }}MB まで</dd></div>
          </dl>
          <p class="small muted">受け取りページでは「保存」ボタンで端末に保存される。</p>
        </section>
        <section class="way" aria-labelledby="h-text">
          <h3 id="h-text">テキストで渡す</h3>
          <ol>
            <li>Google Drive などの外部ストレージに景品を置き、共有リンクを用意する。</li>
            <li>景品ファイルの画面で「テキスト・リンクを追加」から、共有リンクかコードを入力する。</li>
            <li>ガチャの中身で、景品にそのテキストを設定する。</li>
          </ol>
          <p>テキストは容量に数えない。</p>
          <p class="small muted">URL なら受け取りページに「開く」ボタン、それ以外の文章なら「コピー」ボタンが表示される。</p>
        </section>
      </div>
    </section>

    <template v-for="(x, i) in secs" :key="x.id">
      <section :id="x.id" class="sec band" :class="i % 2 ? 'b' : 'a'" :aria-labelledby="`h-${x.id}`">
        <div class="txt">
          <h2 tabindex="-1" :id="`h-${x.id}`">{{ x.h }}</h2>
          <ol v-if="x.ol"><li v-for="t in x.ol" :key="t">{{ t }}</li></ol>
          <ul v-if="x.ul"><li v-for="t in x.ul" :key="t">{{ t }}</li></ul>
          <p v-if="x.note" class="small muted">{{ x.note }}</p>
        </div>
        <div class="stage">
          <div class="hm-screen">
            <Shot class="wide-only" :name="img(x.img).wide.name" :w="img(x.img).wide.w" :h="img(x.img).wide.h" :alt="alt[x.img]" max-h="var(--gd-pic-h)" max-w="var(--gd-pic-w)" :up="1.3" sizes="(min-width: 1200px) 760px, 60vw" />
            <Shot class="narrow-only" :name="img(x.img).narrow.name" :w="img(x.img).narrow.w" :h="img(x.img).narrow.h" :alt="alt[x.img]" max-h="9999px" max-w="calc(100vw - 34px)" sizes="92vw" />
          </div>
        </div>
      </section>
      <!-- 回す はガチャを作るの次。入力と結果の 2 枚を横に並べ、番号つきの注釈で流れを示す -->
      <section v-if="x.id === 'make'" id="run" class="sec band b run" aria-labelledby="h-run">
        <div class="txt">
          <h2 tabindex="-1" id="h-run">回す</h2>
          <ol>
            <li>ガチャ実行で回すガチャを選ぶ。</li>
            <li>メンバーの名前を入力して選ぶか、新しく作る。</li>
            <li>連数を入力して引く。1 万連も 1 回で引ける。</li>
            <li>結果から「受け取りリンクをコピー」で参加者に渡す。「画像で共有」で当たり一覧のカードも作れる。</li>
          </ol>
          <p class="small muted">「記録しないで試す」なら、記録を残さずに試し引きできる。</p>
        </div>
        <div class="pair">
          <div class="hm-screen">
            <Shot class="wide-only" name="run-in" :w="S.runIn.w" :h="S.runIn.h" :alt="alt.in" fit-h="var(--gd-run-h)" max-w="var(--gd-half)" max-h="9999px" sizes="(min-width: 600px) 30vw, 92vw">
              <ol class="hm-notes"><li v-for="n in notesIn" :key="n.n" class="hm-note" :style="n.s"><b>{{ n.n }}</b>{{ n.t }}</li></ol>
            </Shot>
            <Shot class="narrow-only" name="run-sp-in" :w="S.runSpIn.w" :h="S.runSpIn.h" :alt="alt.in" max-h="9999px" sizes="92vw">
              <ol class="hm-notes"><li v-for="n in notesIn" :key="n.n" class="hm-note" :style="n.s"><b>{{ n.n }}</b>{{ n.t }}</li></ol>
            </Shot>
          </div>
          <div class="hm-screen">
            <Shot class="wide-only" name="run-out" :w="S.runOut.w" :h="S.runOut.h" :alt="alt.out" fit-h="var(--gd-run-h)" max-w="var(--gd-half)" max-h="9999px" sizes="(min-width: 600px) 30vw, 92vw">
              <ol class="hm-notes" start="3"><li v-for="n in notesOut" :key="n.n" class="hm-note" :style="n.s"><b>{{ n.n }}</b>{{ n.t }}</li></ol>
            </Shot>
            <Shot class="narrow-only" name="run-sp-out" :w="S.runSpOut.w" :h="S.runSpOut.h" :alt="alt.out" max-h="9999px" sizes="92vw">
              <ol class="hm-notes" start="3"><li v-for="n in notesOut" :key="n.n" class="hm-note" :style="n.s"><b>{{ n.n }}</b>{{ n.t }}</li></ol>
            </Shot>
          </div>
        </div>
      </section>
    </template>

    <section class="end band b" aria-labelledby="h-end">
      <h2 id="h-end">はじめる</h2>
      <p>アカウントなしで、すぐにガチャを作って抽選できる。作ったガチャとメンバーはこのブラウザに保存され、あとでアカウントへ引き継げる。</p>
      <div class="end-btns" :class="{ wait: !sessionReady }">
        <RouterLink class="btn primary big" :to="start.to">{{ start.label }}<Icon name="chevron" /></RouterLink>
        <RouterLink v-if="!user" class="btn" to="/login">ログイン</RouterLink>
      </div>
    </section>

    <footer class="foot small">
      <RouterLink to="/">ホーム</RouterLink>
    </footer>
  </main>
</template>

<style scoped>
.gd { --g1: 8px; --g2: 16px; --g3: 24px; --g4: 40px; --g5: 64px;
  /* 見本の枠の線 2px の分も引く */
  --gd-pic-h: calc(100svh - 2 * var(--g4) - 2px);
  --gd-half: calc((min(100vw, 1280px) - 2 * var(--g3) - var(--g3)) / 2 - 2px);
  --gd-pic-w: min(calc(min(100vw, 1280px) - 2 * var(--g3) - 26em - var(--g4)), 820px);
  --gd-run-h: min(calc(100svh - 2 * var(--g4) - 2px), 560px);
  width: 100%; max-width: 1280px; margin: 0 auto; padding: 0 var(--g3); display: grid; }
.band { background: var(--hm-bg); box-shadow: 0 0 0 100vmax var(--hm-bg); clip-path: inset(0 -100vmax); }
.band.a { --hm-bg: var(--color-background); }
.band.b { --hm-bg: var(--hm-band); }

.first { display: grid; grid-template-rows: auto 1fr; padding-top: max(var(--g1), env(safe-area-inset-top)); padding-bottom: var(--g4); }
.top { display: flex; align-items: center; justify-content: space-between; gap: var(--g3); min-height: 48px; }
.brand { display: flex; align-items: center; gap: var(--g2); font-weight: 800; font-size: var(--text-lg); white-space: nowrap; color: var(--color-foreground); text-decoration: none; }
.mark { width: 32px; height: 32px; flex: none; }
.links { display: flex; gap: 0 var(--g3); }
.links a { display: inline-flex; align-items: center; min-height: 44px; font-weight: 700; font-size: var(--text-sm); color: var(--color-foreground); }

.cover { display: grid; align-content: center; justify-items: center; gap: var(--g2); text-align: center; padding-block: var(--g4); }
.cover h1 { font-size: clamp(32px, 4vw, var(--text-3xl)); font-weight: 800; outline: none; }
.lead { color: var(--color-muted-foreground); font-size: var(--text-lg); word-break: auto-phrase; text-wrap: balance; }
.toc ol { display: grid; grid-template-columns: repeat(4, minmax(0, 13rem)); gap: var(--g1); padding: 0; margin: var(--g2) 0 0; list-style: none; }
.toc a { display: flex; align-items: center; gap: var(--g2); min-height: 56px; padding: 0 var(--g2); border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-card); color: var(--color-foreground); font-weight: 700; text-decoration: none; text-align: left; }
.toc b { display: grid; place-items: center; width: 28px; height: 28px; flex: none; border-radius: 50%; background: var(--color-primary); color: var(--color-on-primary); font-size: var(--text-sm); }
@media (hover: hover) and (pointer: fine) { .toc a:hover { border-color: var(--color-input); } }

/* 節: 横長の画面は文を左・見本を右に並べ、1 節を 1 画面に収める */
.sec { display: grid; grid-template-columns: minmax(0, 26em) minmax(0, 1fr); align-items: center; gap: var(--g4); padding-block: var(--g4); scroll-margin-top: 0; }
.txt { display: grid; gap: var(--g2); align-content: center; line-height: 1.7; }
.txt h2 { font-size: var(--text-xl); outline: none; }
.txt ol { padding-left: 1.4em; list-style: decimal; display: grid; gap: var(--g1); margin: 0; }
.txt ul { padding-left: 1.2em; list-style: disc; display: grid; gap: var(--g1); margin: 0; }
.txt p, .txt li { word-break: auto-phrase; }
.stage { display: grid; place-items: center; min-width: 0; }
.hm-screen { max-width: 100%; width: fit-content; }
.pair { display: flex; justify-content: center; align-items: flex-start; gap: var(--g3); min-width: 0; }
.pair > .hm-screen { flex: 0 1 auto; min-width: 0; }

.ways { display: grid; grid-template-columns: 1fr 1fr; gap: var(--g2); align-items: start; }
.way { display: grid; gap: var(--g1); align-content: start; padding: var(--g3); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); line-height: 1.7; }
.way h3 { font-size: var(--text-lg); }
.way ol { padding-left: 1.4em; list-style: decimal; display: grid; gap: 4px; margin: 0; }
.lim { display: grid; gap: 4px; margin: 0; }
.lim div { display: flex; justify-content: space-between; gap: var(--g3); border-top: 1px solid var(--color-border); padding-top: 4px; }
.lim dt { color: var(--color-muted-foreground); }
.lim dd { margin: 0; font-weight: 700; }

.end { display: grid; gap: var(--g2); justify-items: center; text-align: center; padding-block: var(--g5); }
.end h2 { font-size: var(--text-xl); }
.end p { color: var(--color-muted-foreground); max-width: 32em; line-height: 1.6; word-break: auto-phrase; }
.end-btns { display: grid; grid-template-columns: 1fr 1fr; gap: var(--g1); width: min(100%, 28rem); margin-top: var(--g1); }
.end-btns .btn { width: 100%; }
.end-btns .big { gap: var(--g3); padding: 0 var(--g3); }
.end-btns > .btn:only-child { grid-column: 1 / -1; }
@media (max-width: 419px) { .end-btns { grid-template-columns: 1fr; } }

.foot { display: flex; flex-wrap: wrap; gap: 0 var(--g3); padding-block: var(--g1); }
.foot a { display: inline-flex; align-items: center; min-height: 44px; color: var(--color-muted-foreground); }
.wait { visibility: hidden; }
.narrow-only { display: none; }

@media (min-width: 600px) and (min-height: 501px) {
  .first, .sec { min-height: 100svh; box-sizing: border-box; }
}
/* 回す は 2 枚を並べるので、文を上・2 枚を下に置く */
.run { grid-template-columns: minmax(0, 1fr); justify-items: center; gap: var(--g3); }
.run .txt { max-width: 60em; }
.run .txt ol { grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: var(--g4); }
.gd .run { --gd-run-h: min(calc(100svh - 2 * var(--g4) - 13.5em), 560px); }

/* タブレット縦・狭い横長: 文を上、見本を下 */
@media (max-width: 1023px) and (min-width: 600px) {
  .gd { --gd-pic-w: calc(100vw - 2 * var(--g3)); --gd-pic-h: calc(100svh - 2 * var(--g4) - 18em); }
  .sec { grid-template-columns: minmax(0, 1fr); gap: var(--g3); }
  .toc ol { grid-template-columns: repeat(2, minmax(0, 15rem)); }
  .run .txt ol { grid-template-columns: 1fr; }
  .gd .run { --gd-run-h: min(calc(100svh - 2 * var(--g4) - 18em), 520px); }
}
/* 低い横長（スマホの横向き）: 詰める */
@media (min-width: 600px) and (max-height: 500px) {
  .gd { --g4: 16px; --gd-pic-h: calc(100svh - 34px); --gd-pic-w: calc(100vw - 2 * var(--g3) - 22em - var(--g3)); --gd-half: calc((100vw - 2 * var(--g3) - 22em - 2 * var(--g3)) / 2 - 2px); }
  .sec { grid-template-columns: minmax(0, 22em) minmax(0, 1fr); gap: var(--g3); }
  .txt { gap: var(--g1); font-size: var(--text-sm); line-height: 1.5; }
  .txt h2 { font-size: var(--text-lg); }
  .ways { grid-template-columns: 1fr; }
  .way { padding: var(--g2); font-size: var(--text-sm); line-height: 1.5; }
  .sec#give { grid-template-columns: minmax(0, 16em) minmax(0, 1fr); }
  .sec#give .ways { grid-template-columns: 1fr 1fr; }
  .run { grid-template-columns: minmax(0, 22em) minmax(0, 1fr); justify-items: stretch; }
  .run .txt ol { grid-template-columns: 1fr; }
  .gd .run { --gd-run-h: calc(100svh - 34px); }
  .cover { gap: var(--g1); padding-block: var(--g1); }
  .cover h1 { font-size: var(--text-xl); }
  .lead { font-size: var(--text-sm); }
  .toc ol { margin-top: 0; }
  .toc a { min-height: 44px; }
}
/* スマホの縦向き: スマホの幅で撮った見本に替え、縦に並べる */
@media (max-width: 599px) {
  .gd { padding-inline: var(--g2); }
  .sec, .run { grid-template-columns: minmax(0, 1fr); gap: var(--g3); }
  .wide-only { display: none; }
  .narrow-only { display: block; }
  .ways { grid-template-columns: 1fr; }
  .toc ol { grid-template-columns: 1fr; width: 100%; }
  .cover { justify-items: stretch; }
  .run .txt ol { grid-template-columns: 1fr; }
  .pair { flex-direction: column; align-items: stretch; justify-self: stretch; }
  .run { justify-items: stretch; }
  .hm-screen, .stage { width: auto; }
  .end { padding-block: var(--g4); }
}
</style>
