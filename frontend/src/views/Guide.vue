<script setup lang="ts">
// 使い方ガイド（2026-11-27 利用者「サイドバーを入れ、使い方の説明をさらに詳細に」）。
// 本文は domain/guideDoc.ts。章ごとの目次を左に置き、今見ている章を強調する。
// 横幅が狭い画面（960px 未満）は目次を上の帯に畳み、押すと開く。
// 見本の画像はホームと同じ物（components/home/shots.ts）を使う。
import { computed, h, nextTick, onBeforeUnmount, onMounted, ref, type FunctionalComponent } from 'vue'
import Shot from '../components/home/Shot.vue'
import Icon from '../components/Icon.vue'
import { shots as S } from '../components/home/shots.ts'
import '../components/home/home.css'
import { chapters, type Block } from '../domain/guideDoc.ts'
import { sessionReady, user } from '../store/session.ts'
import { features } from '../store/features.ts'
import { signedInHome } from '../domain/mode.ts'

const start = computed(() => user.value ? { to: signedInHome(user.value, features.value.billing), label: `${user.value.username ?? user.value.email} のガチャ` } : { to: '/local', label: '登録なしで試す' })

// ---- 目次: 今の章と、狭い画面での開閉
const cur = ref(chapters[0].id)
const curTitle = computed(() => chapters.find((c) => c.id === cur.value)?.title ?? '')
const open = ref(false)
const bar = ref<HTMLElement | null>(null)
const toggle = ref<HTMLButtonElement | null>(null)
const narrow = () => !!bar.value && getComputedStyle(bar.value).position === 'sticky' && window.matchMedia('(max-width: 959px)').matches
const offset = () => (narrow() ? (bar.value?.offsetHeight ?? 0) : 0) + 12

function spy() {
  const y = offset() + 24
  let id = chapters[0].id
  for (const c of chapters) {
    const el = document.getElementById(c.id)
    if (el && el.getBoundingClientRect().top <= y) id = c.id
  }
  // 一番下まで来たら最後の章
  if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2) id = chapters[chapters.length - 1].id
  cur.value = id
}
let raf = 0
const onScroll = () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; spy() }) }
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape' && open.value) { open.value = false; toggle.value?.focus() }
}
onMounted(() => { window.addEventListener('scroll', onScroll, { passive: true }); window.addEventListener('resize', onScroll); document.addEventListener('keydown', onKey); spy() })
onBeforeUnmount(() => { window.removeEventListener('scroll', onScroll); window.removeEventListener('resize', onScroll); document.removeEventListener('keydown', onKey); cancelAnimationFrame(raf) })

// ハッシュの履歴（mock のデモ）でも動くよう、URL のハッシュは使わずにその章へ移る
async function jump(id: string) {
  open.value = false
  await nextTick()
  const el = document.getElementById(id)
  if (!el) return
  window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - offset() })
  cur.value = id
  el.querySelector('h2')?.focus({ preventScroll: true })
}

// ---- 見本の画像
type ShotKey = Exclude<Extract<Block, { shot: unknown }>['shot'], 'run'>
const alt: Record<ShotKey | 'in' | 'out', string> = {
  in: '回す画面の入力 メンバーにみるく姫、連数に 10000 と入れたところ',
  out: '10000 連の結果 景品ごとの個数にまとまり、受け取りリンクが出ている',
  pity: '天井の設定 1 回 11 連以上で SR 以上を確定、累計 50 連で残り全部を確定',
  people: 'メンバーの名簿 11 月の配信と誕生日配信の参加者が 1 つに並ぶ',
  receive: '受け取りページ 当たった景品の一覧と保存',
  discord: 'Discord の送り先 メンバーごとに個人チャンネルが紐づいている',
  local: '登録なしで使う画面 闇・デジタル・リアグ・役職・空のガチャの見本が並ぶ',
}
const size = (k: string) => (S as Record<string, { w: number; h: number }>)[k]
const img = (k: ShotKey) => ({ wide: { name: k, ...size(k) }, narrow: { name: `${k}-sp`, ...size(`${k}Sp`) } })
// 回す画面の注釈。位置は切り出した画像に対する %
const notesIn = [{ n: 1, t: '名前を入れる', s: { top: '25%', right: '4%' } }, { n: 2, t: '1 万連も 1 回で', s: { top: '73%', left: '5%' } }]
const notesOut = [{ n: 3, t: '景品ごとにまとまる', s: { top: '26.5%', left: '36%' } }, { n: 4, t: 'リンクを送るだけ', s: { top: '96%', right: '4%' } }]
// 本文の **…** だけを強調にする（v-html は使わない）
const rich = (t: string) => t.split(/\*\*(.+?)\*\*/).map((x, i) => ({ t: x, b: i % 2 === 1 })).filter((x) => x.t)
const R: FunctionalComponent<{ s: string }> = (p) => rich(p.s).map((x) => (x.b ? h('strong', x.t) : x.t))
R.props = ['s']
const is = <K extends string>(b: Block, k: K): b is Extract<Block, Record<K, unknown>> => k in b
</script>

<template>
  <main id="main" class="hm gd" tabindex="-1">
    <header class="top">
      <RouterLink class="brand" to="/"><svg class="mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="var(--color-primary)" /><path d="M8 13h16v11H8zM6 9h20v4H6zM16 9v15" fill="none" stroke="var(--color-on-primary)" stroke-width="2.5" stroke-linejoin="round" /></svg><span translate="no">ガチャボックス</span></RouterLink>
      <nav class="links" aria-label="ガイド">
        <RouterLink to="/">ホーム</RouterLink>
        <RouterLink v-if="!user" to="/login">ログイン</RouterLink>
      </nav>
    </header>

    <div class="doc">
      <nav ref="bar" class="side" :class="{ open }" aria-label="目次">
        <button ref="toggle" class="side-toggle" type="button" :aria-expanded="open" aria-controls="toc-list" @click="open = !open">
          <Icon name="list" size="sm" /><span class="side-label">目次</span><span class="side-cur">{{ curTitle }}</span><Icon class="chev" name="chevron" size="sm" />
        </button>
        <ol id="toc-list" class="side-list">
          <li v-for="(c, i) in chapters" :key="c.id">
            <a :href="`#${c.id}`" :aria-current="cur === c.id ? 'location' : undefined" @click.prevent="jump(c.id)"><b class="n num">{{ i + 1 }}</b><span>{{ c.title }}</span></a>
          </li>
        </ol>
      </nav>

      <div class="body">
        <div class="cover">
          <h1 tabindex="-1">使い方ガイド</h1>
          <p class="lead">アカウント作成から景品の登録、ガチャの作成、配信での抽選、結果の確認までの手順</p>
        </div>

        <section v-for="(c, ci) in chapters" :id="c.id" :key="c.id" class="ch" :aria-labelledby="`h-${c.id}`">
          <h2 :id="`h-${c.id}`" tabindex="-1"><b class="n num" aria-hidden="true">{{ ci + 1 }}</b>{{ c.title }}</h2>
          <p class="ch-lead">{{ c.lead }}</p>
          <div v-if="c.todo?.length" class="todo">
            <h3 class="todo-h">やること</h3>
            <ol><li v-for="t in c.todo" :key="t"><Icon name="check" size="sm" /><span><R :s="t" /></span></li></ol>
          </div>
          <template v-for="pt in c.parts.filter((x) => !x.paid || features.billing)" :key="pt.h">
            <h3>{{ pt.h }}</h3>
            <template v-for="(b, bi) in pt.blocks" :key="bi">
              <p v-if="is(b, 'p')"><R :s="b.p" /></p>
              <ol v-else-if="is(b, 'steps')" class="steps"><li v-for="t in b.steps" :key="t"><R :s="t" /></li></ol>
              <ul v-else-if="is(b, 'list')" class="bul"><li v-for="t in b.list" :key="t"><R :s="t" /></li></ul>
              <dl v-else-if="is(b, 'fields')" class="fields"><div v-for="[k, v] in [...b.fields, ...(features.billing ? b.paidFields ?? [] : [])]" :key="k"><dt>{{ k }}</dt><dd><R :s="v" /></dd></div></dl>
              <div v-else-if="is(b, 'tips')" class="tips">
                <h4><Icon name="alert" size="sm" />つまずきやすい点</h4>
                <ul class="bul"><li v-for="t in b.tips" :key="t"><R :s="t" /></li></ul>
              </div>
              <div v-else-if="is(b, 'shot') && b.shot === 'run'" class="fig pair">
                <Shot class="hm-screen wide-only" name="run-in" :w="S.runIn.w" :h="S.runIn.h" :alt="alt.in" max-w="100%" max-h="60svh" sizes="(min-width: 960px) 360px, 46vw">
                  <ol class="hm-notes"><li v-for="n in notesIn" :key="n.n" class="hm-note" :style="n.s"><b>{{ n.n }}</b>{{ n.t }}</li></ol>
                </Shot>
                <Shot class="hm-screen wide-only" name="run-out" :w="S.runOut.w" :h="S.runOut.h" :alt="alt.out" max-w="100%" max-h="60svh" sizes="(min-width: 960px) 360px, 46vw">
                  <ol class="hm-notes" start="3"><li v-for="n in notesOut" :key="n.n" class="hm-note" :style="n.s"><b>{{ n.n }}</b>{{ n.t }}</li></ol>
                </Shot>
                <Shot class="hm-screen narrow-only" name="run-sp-in" :w="S.runSpIn.w" :h="S.runSpIn.h" :alt="alt.in" max-w="100%" max-h="9999px" sizes="92vw">
                  <ol class="hm-notes"><li v-for="n in notesIn" :key="n.n" class="hm-note" :style="n.s"><b>{{ n.n }}</b>{{ n.t }}</li></ol>
                </Shot>
                <Shot class="hm-screen narrow-only" name="run-sp-out" :w="S.runSpOut.w" :h="S.runSpOut.h" :alt="alt.out" max-w="100%" max-h="9999px" sizes="92vw">
                  <ol class="hm-notes" start="3"><li v-for="n in notesOut" :key="n.n" class="hm-note" :style="n.s"><b>{{ n.n }}</b>{{ n.t }}</li></ol>
                </Shot>
              </div>
              <div v-else-if="is(b, 'shot')" class="fig">
                <Shot class="hm-screen wide-only" :name="img(b.shot as ShotKey).wide.name" :w="img(b.shot as ShotKey).wide.w" :h="img(b.shot as ShotKey).wide.h" :alt="alt[b.shot as ShotKey]" max-w="100%" max-h="60svh" sizes="(min-width: 960px) 720px, 92vw" />
                <Shot class="hm-screen narrow-only" :name="img(b.shot as ShotKey).narrow.name" :w="img(b.shot as ShotKey).narrow.w" :h="img(b.shot as ShotKey).narrow.h" :alt="alt[b.shot as ShotKey]" max-w="100%" max-h="9999px" sizes="92vw" />
              </div>
            </template>
          </template>
        </section>

        <section class="end" aria-labelledby="h-end">
          <h2 id="h-end">はじめる</h2>
          <p>アカウントなしで、すぐにガチャを作成して抽選できます。作成したガチャと参加者はこのブラウザに保存され、あとでアカウントへ引き継げます。</p>
          <div class="end-btns" :class="{ wait: !sessionReady }">
            <RouterLink class="btn primary big" :to="start.to">{{ start.label }}<Icon name="chevron" /></RouterLink>
            <RouterLink v-if="!user" class="btn" to="/login">ログイン</RouterLink>
          </div>
        </section>

        <footer class="foot small">
          <RouterLink to="/">ホーム</RouterLink>
        </footer>
      </div>
    </div>
  </main>
</template>

<style scoped>
.gd { width: 100%; max-width: 1200px; margin: 0 auto; padding: 0 var(--gutter); }
.top { display: flex; align-items: center; justify-content: space-between; gap: var(--space-6); min-height: 56px; padding-top: env(safe-area-inset-top); }
.brand { display: flex; align-items: center; gap: var(--space-3); font-weight: 800; font-size: var(--text-lg); white-space: nowrap; color: var(--color-foreground); text-decoration: none; }
.mark { width: 32px; height: 32px; flex: none; }
.links { display: flex; gap: 0 var(--space-6); }
.links a { display: inline-flex; align-items: center; min-height: 44px; font-weight: 700; font-size: var(--text-sm); color: var(--color-foreground); }

/* 横長: 左に目次、右に本文 */
.doc { display: grid; grid-template-columns: 15rem minmax(0, 46rem); justify-content: center; gap: var(--space-16); align-items: start; }
.side { position: sticky; top: 0; max-height: 100svh; overflow-y: auto; padding-block: var(--space-8); }
.side-toggle { display: none; }
.side-list { display: grid; gap: var(--space-1); margin: 0; padding: 0; list-style: none; }
.side-list a { display: flex; align-items: center; gap: var(--space-3); min-height: 40px; padding: 0 var(--space-3); border-radius: var(--radius-md); color: var(--color-muted-foreground); font-weight: 600; text-decoration: none; }
.side-list a[aria-current="location"] { background: var(--color-muted); color: var(--color-primary-text); box-shadow: inset 3px 0 0 var(--color-primary); }
@media (hover: hover) and (pointer: fine) { .side-list a:hover { background: var(--color-muted); color: var(--color-foreground); } }
.n { display: inline-grid; place-items: center; width: 24px; height: 24px; flex: none; border-radius: 50%; background: var(--color-muted); color: var(--color-foreground); font-size: var(--text-xs); }
.side-list a[aria-current="location"] .n { background: var(--color-primary); color: var(--color-on-primary); }

.body { min-width: 0; padding-bottom: var(--space-8); }
.cover { display: grid; gap: var(--space-3); padding-block: var(--space-8) var(--space-6); }
.cover h1 { font-size: clamp(1.75rem, calc(1.75rem + 2vw), var(--text-3xl)); font-weight: 800; outline: none; }
.lead { color: var(--color-muted-foreground); font-size: var(--text-lg); line-height: 1.6; word-break: auto-phrase; }

.ch { padding-block: var(--space-8); border-top: 1px solid var(--color-border); line-height: 1.8; }
.ch h2 { display: flex; align-items: center; gap: var(--space-3); font-size: var(--text-2xl); color: var(--color-foreground); outline: none; }
.ch h2 .n { width: 32px; height: 32px; font-size: var(--text-sm); background: var(--color-primary); color: var(--color-on-primary); }
.ch-lead { margin-top: var(--space-3); color: var(--color-muted-foreground); }
.ch h3 { margin-top: var(--space-8); font-size: var(--text-lg); }
.ch p, .ch li, .ch dd { word-break: auto-phrase; }
.ch > p, .ch > ol, .ch > ul, .ch > dl, .ch > .tips, .ch > .fig { margin-top: var(--space-3); }
.steps { padding-left: 1.6em; list-style: decimal; display: grid; gap: var(--space-2); }
.steps li::marker { font-weight: 700; color: var(--color-primary-text); }
.bul { padding-left: 1.2em; list-style: disc; display: grid; gap: var(--space-2); }

.fields { display: grid; margin: 0; border-top: 1px solid var(--color-border); }
.fields div { display: grid; grid-template-columns: 11em minmax(0, 1fr); gap: var(--space-4); padding-block: var(--space-3); border-bottom: 1px solid var(--color-border); }
.fields dt { font-weight: 700; }
.fields dd { margin: 0; }

.todo { margin-top: var(--space-4); padding: var(--space-4) var(--space-6); border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-card); }
.ch .todo-h { margin: 0 0 var(--space-2); font-size: var(--text-sm); color: var(--color-muted-foreground); }
.todo ol { display: grid; gap: var(--space-2); margin: 0; padding: 0; list-style: none; }
.todo li { display: flex; gap: var(--space-2); align-items: baseline; font-weight: 700; }
.todo li :deep(svg) { flex: none; color: var(--color-primary-text); transform: translateY(2px); }
.ch strong { font-weight: 800; }
.tips { padding: var(--space-4) var(--space-6); border-radius: var(--radius-lg); background: var(--hm-band); box-shadow: inset 3px 0 0 var(--color-primary); }
.tips h4 { display: flex; align-items: center; gap: var(--space-2); font-size: var(--text-sm); font-weight: 700; margin: 0 0 var(--space-2); }
.tips .bul { font-size: var(--text-sm); }

.fig { display: block; }
.fig > .hm-screen { margin-inline: auto; }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-6); align-items: start; }
.narrow-only { display: none; }

.end { display: grid; gap: var(--space-3); justify-items: center; text-align: center; padding-block: var(--space-12); border-top: 1px solid var(--color-border); }
.end h2 { font-size: var(--text-xl); color: var(--color-foreground); }
.end p { color: var(--color-muted-foreground); max-width: 32em; line-height: 1.6; word-break: auto-phrase; }
.end-btns { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-2); width: min(100%, 28rem); margin-top: var(--space-2); }
.end-btns .btn { width: 100%; }
.end-btns .big { gap: var(--space-6); padding: 0 var(--space-6); }
.end-btns > .btn:only-child { grid-column: 1 / -1; }
.foot { display: flex; gap: 0 var(--space-6); }
.foot a { display: inline-flex; align-items: center; min-height: 44px; color: var(--color-muted-foreground); }
.wait { visibility: hidden; }

/* 狭い画面: 目次は上の帯に畳む */
@media (max-width: 959px) {
  .doc { grid-template-columns: minmax(0, 1fr); gap: 0; }
  .side { z-index: var(--z-bar); max-height: none; overflow: visible; margin-inline: calc(-1 * var(--gutter)); padding: 0 var(--gutter); background: var(--color-background); border-bottom: 1px solid var(--color-border); }
  .side-toggle { display: flex; align-items: center; gap: var(--space-2); width: 100%; min-height: 48px; padding: 0; border: 0; background: none; color: var(--color-foreground); font: inherit; font-weight: 700; text-align: left; }
  .side-label { flex: none; }
  .side-cur { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--color-muted-foreground); font-weight: 500; }
  .side-cur::before { content: '·'; margin-right: var(--space-2); }
  .chev { transform: rotate(90deg); transition: transform .15s; }
  .open .chev { transform: rotate(-90deg); }
  .side-list { display: none; position: absolute; left: 0; right: 0; top: 100%; max-height: min(70svh, 32rem); overflow-y: auto; padding: var(--space-2) var(--gutter) var(--space-3); background: var(--color-card); border-bottom: 1px solid var(--color-border); box-shadow: 0 16px 24px -16px rgb(0 0 0 / .35); }
  .open .side-list { display: grid; }
  .side-list a { min-height: 44px; }
  .cover { padding-top: var(--space-6); }
}
@media (prefers-reduced-motion: reduce) { .chev { transition: none; } }
@media (max-width: 599px) {
  .wide-only { display: none; }
  .narrow-only { display: block; }
  .pair { grid-template-columns: 1fr; }
  .fields div { grid-template-columns: minmax(0, 1fr); gap: var(--space-1); }
  .ch h2 { font-size: var(--text-xl); }
  .todo { margin-top: var(--space-4); padding: var(--space-4) var(--space-6); border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-card); }
.ch .todo-h { margin: 0 0 var(--space-2); font-size: var(--text-sm); color: var(--color-muted-foreground); }
.todo ol { display: grid; gap: var(--space-2); margin: 0; padding: 0; list-style: none; }
.todo li { display: flex; gap: var(--space-2); align-items: baseline; font-weight: 700; }
.todo li :deep(svg) { flex: none; color: var(--color-primary-text); transform: translateY(2px); }
.ch strong { font-weight: 800; }
.tips { padding: var(--space-3) var(--space-4); }
}
@media (max-width: 419px) { .end-btns { grid-template-columns: 1fr; } }
</style>
