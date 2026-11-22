<script setup lang="ts">
// 使い方ガイド（2026-11-22 利用者）。景品の渡し方で 2 本に分け、そのあとは共通の流れ。
// 書くのは master にある機能だけ。容量の数字は domain/guide.ts、config.py と照らし合わせ済みから出す。
import BackLink from '../components/BackLink.vue'
import ShotFigure from '../components/guide/ShotFigure.vue'
import { FILE_MAX_MB, QUOTA_MB, shots } from '../domain/guide.ts'
import { user } from '../store/session.ts'
const shot = (k: string) => shots.find((s) => s.key === k)!
const toc = [
  ['give', '景品の渡し方'], ['start', 'はじめる'], ['make', 'ガチャを作る'], ['run', '回す'],
  ['members', 'メンバーと pt'], ['receive', '受け取りリンク'], ['discord', 'Discord'], ['local', '端末だけで使う'],
] as const
// ハッシュの履歴（mock のデモ）でも動くよう、URL のハッシュは使わずにその節へ移る
function jump(id: string) { const el = document.getElementById(id); el?.scrollIntoView({ block: 'start' }); el?.querySelector('h2')?.focus({ preventScroll: true }) }
</script>

<template>
  <main id="main" class="page guide" tabindex="-1">
    <header class="bar"><BackLink :to="user ? '/p' : '/'" :label="user ? 'プロジェクト一覧へ' : 'ホームへ'" /><h1>使い方ガイド</h1></header>

    <nav class="toc" aria-label="目次">
      <ol><li v-for="[id, t] in toc" :key="id"><a :href="`#${id}`" @click.prevent="jump(id)">{{ t }}</a></li></ol>
    </nav>

    <article class="doc">
      <section id="give" aria-labelledby="h-give">
        <h2 tabindex="-1" id="h-give">景品の渡し方</h2>
        <p>景品はファイルかテキストのどちらかで渡します。リアグもデジタルも手順は同じです。</p>
        <div class="two">
          <section class="way" aria-labelledby="h-file">
            <h3 id="h-file">ファイルで渡す</h3>
            <ol>
              <li>景品ファイルの画面で「追加」からファイルを上げます。</li>
              <li>ガチャの中身で、景品にそのファイルを設定します。</li>
            </ol>
            <dl class="lim">
              <div><dt>1 ファイル</dt><dd class="num">{{ FILE_MAX_MB }}MB まで</dd></div>
              <div><dt>配信者 1 人の合計</dt><dd class="num">{{ QUOTA_MB }}MB まで</dd></div>
            </dl>
            <p class="small muted">受け取りページでは「保存」ボタンで端末に保存されます。</p>
          </section>
          <section class="way" aria-labelledby="h-text">
            <h3 id="h-text">テキストで渡す</h3>
            <ol>
              <li>Google Drive などの外部ストレージに景品を置き、共有リンクを用意します。</li>
              <li>景品ファイルの画面で「テキスト・リンクを追加」から、共有リンクかコードを入れます。</li>
              <li>ガチャの中身で、景品にそのテキストを設定します。</li>
            </ol>
            <p>テキストは容量に数えません。</p>
            <p class="small muted">URL なら受け取りページに「開く」ボタン、それ以外の文章なら「コピー」ボタンが出ます。</p>
          </section>
        </div>
        <p>ここから先の流れはどちらも同じです。</p>
      </section>

      <section id="start" aria-labelledby="h-start">
        <h2 tabindex="-1" id="h-start">はじめる</h2>
        <ol>
          <li>ホームの「登録なしで試す」で、アカウントなしでガチャを作って回せます。</li>
          <li>受け取りリンクを使うときは「アカウントを作る」からアカウントを作ります。端末で作ったガチャとメンバーは、そのとき引き継げます。</li>
        </ol>
      </section>

      <section id="make" aria-labelledby="h-make">
        <h2 tabindex="-1" id="h-make">ガチャを作る</h2>
        <ol>
          <li>プロジェクト一覧の「新しいプロジェクト」でプロジェクトを作ります。配信の企画ごとに 1 つが目安です。</li>
          <li>ガチャ設定でガチャを作ります。前に作ったガチャの「複製」からも作れます。</li>
          <li>ガチャの中身で景品を追加し、レアリティごとの確率を決めます。確率は固定 % と重みから選べます。</li>
          <li>必要なら天井・在庫・配ポス特典・排出率の公開を設定します。細かい設定は畳んであり、触らなければそのまま回せます。</li>
        </ol>
        <ShotFigure :shot="shot('set')" />
      </section>

      <section id="run" aria-labelledby="h-run">
        <h2 tabindex="-1" id="h-run">回す</h2>
        <ol>
          <li>ガチャ実行で回すガチャを選びます。</li>
          <li>メンバーの名前を入れて選ぶか、新しく作ります。</li>
          <li>連数を入れて引きます。1 万連も 1 回で引けます。</li>
          <li>結果から「受け取りリンクをコピー」で参加者に渡します。「画像で共有」で当たり一覧のカードも作れます。</li>
        </ol>
        <p class="small muted">「記録しないで試す」なら、記録を残さずに試し引きできます。</p>
        <ShotFigure :shot="shot('run')" />
      </section>

      <section id="members" aria-labelledby="h-members">
        <h2 tabindex="-1" id="h-members">メンバーと pt</h2>
        <ul>
          <li>メンバーは全部のプロジェクトで共通の名簿です。名前の空白や全角半角が違っても検索で見つかります。</li>
          <li>同じ名前のメンバーは作れません。</li>
          <li>ガチャの中身で 1 回の pt を設定すると、連数から使った pt を記録します。まとめ買いの値段も設定できます。</li>
          <li>値段をあとで変えても、前に引いた記録は変わりません。メンバーの詳細で引いた pt の合計を見られます。</li>
        </ul>
      </section>

      <section id="receive" aria-labelledby="h-receive">
        <h2 tabindex="-1" id="h-receive">受け取りリンク</h2>
        <ul>
          <li>受け取りリンクは参加者ごとに 1 本です。プロジェクトの参加者の詳細にある「リンクをコピー」でも取れます。</li>
          <li>参加者はログインなしで受け取りページを開けます。</li>
          <li>参加者がアカウントを作ると、自分の景品の画面で複数の配信者の受け取りリンクを追加して 1 つのページで見られます。</li>
        </ul>
        <ShotFigure :shot="shot('receive')" />
      </section>

      <section id="discord" aria-labelledby="h-discord">
        <h2 tabindex="-1" id="h-discord">Discord</h2>
        <ol>
          <li>Discord の画面で「Bot をサーバーに招待」から、特典配布用のサーバーに Bot を招待します。サーバーは複数追加できます。</li>
          <li>個人チャンネルのあるカテゴリを選び、送り先の一覧に表示するカテゴリとチャンネルの作成先を決めます。</li>
          <li>送り先でメンバーと個人チャンネルを紐づけます。メンバーを作るときにも設定できます。「テスト」で 1 通送って確かめられます。</li>
          <li>紐づいたメンバーが引くと、結果がそのチャンネルに自動で送られます。</li>
        </ol>
        <p class="small muted">サイトに Bot が設定されていない間は「準備中です」と出ます。</p>
      </section>

      <section id="local" aria-labelledby="h-local">
        <h2 tabindex="-1" id="h-local">端末だけで使う</h2>
        <ul>
          <li>「登録なしで試す」で作ったガチャは、このブラウザの中だけに保存されます。サーバーには送りません。</li>
          <li>別の端末へ移すときは「書き出し」と「読み込み」を使います。</li>
          <li>アカウントを作ると、ガチャとメンバーをそのまま引き継げます。</li>
        </ul>
      </section>
    </article>
  </main>
</template>

<style scoped>
@media (min-width: 768px) { .guide { max-width: 760px; } }
.toc ol { display: flex; flex-wrap: wrap; gap: var(--space-1) var(--space-2); padding: 0; list-style: none; }
.toc a { display: inline-flex; align-items: center; min-height: 36px; padding: 0 var(--space-3); border: 1px solid var(--color-border); border-radius: 999px; color: var(--color-foreground); text-decoration: none; font-size: var(--text-sm); }
@media (hover: hover) and (pointer: fine) { .toc a:hover { background: var(--color-muted); } }
.doc { display: grid; gap: var(--space-12); margin-top: var(--space-6); line-height: 1.8; }
.doc > section { display: grid; gap: var(--space-3); scroll-margin-top: var(--space-4); }
.doc h2 { font-size: var(--text-xl); outline: none; }
.doc h3 { font-size: var(--text-lg); }
.doc ol { padding-left: 1.4em; list-style: decimal; display: grid; gap: var(--space-1); }
.doc ul { padding-left: 1.2em; list-style: disc; display: grid; gap: var(--space-1); }
.two { display: grid; gap: var(--space-3); }
@media (min-width: 768px) { .two { grid-template-columns: 1fr 1fr; } }
.way { background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); display: grid; gap: var(--space-2); align-content: start; padding: var(--space-4); }
.lim { display: grid; gap: var(--space-1); margin: 0; }
.lim div { display: flex; justify-content: space-between; gap: var(--space-3); border-top: 1px solid var(--color-border); padding-top: var(--space-1); }
.lim dt { color: var(--color-muted-foreground); }
.lim dd { margin: 0; font-weight: 700; }
</style>
