// 公開ページ・ログインまわり・受け取りの画面を新しいデザインのモック（docs/design/mock の pubShell・rcvBar・viewReceive、2026-11-28）に合わせる。
// 枠・左右の割り付け・今ある機能（広告・一括保存・記録・テーマ・自分の景品）が残っているかを見る
import { fileURLToPath } from 'node:url'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const SRC = fileURLToPath(new URL('../src/', import.meta.url))
const read = (p: string) => readFileSync(SRC + p, 'utf8')
const tpl = (p: string) => (read(p).match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '').replace(/<!--[\s\S]*?-->/g, '')

test('公開ページは PubShell の枠（上のバー・本文・下の規約）に入れる', () => {
  for (const f of ['views/Auth.vue', 'views/Terms.vue', 'views/Privacy.vue', 'views/Explore.vue', 'views/PublicProject.vue', 'views/MyPrizes.vue', 'views/LocalList.vue', 'views/LocalHistory.vue',
    'views/auth/Forgot.vue', 'views/auth/Reset.vue', 'views/auth/Invite.vue', 'views/auth/SignupEmail.vue', 'views/auth/SignupTerms.vue']) {
    assert.match(tpl(f), /<PubShell[\s>]/, f)
    assert.doesNotMatch(tpl(f), /class="page\b/, `${f}: 古い .page を使わない`)
  }
  const s = tpl('components/PubShell.vue')
  assert.match(s, /class="pub-top"/)
  assert.match(s, /<main id="main"/)
  assert.match(s, /class="wrap pub-foot/)
})

test('文書のページ（規約・プライバシー）は左に目次、右に本文', () => {
  for (const f of ['views/Terms.vue', 'views/Privacy.vue']) {
    const t = tpl(f)
    assert.match(t, /class="doc-grid"/, f)
    assert.match(t, /class="card doc-toc"/, f)
    assert.match(t, /class="doc-sec"/, f)
  }
})

test('受け取りページ: 上のバー・左に概要と一括保存・右に景品（mock の viewReceive）', () => {
  const t = tpl('views/Receive.vue')
  assert.match(t, /<RcvTop \/>/)
  assert.match(t, /class="pub rcv themed" :style="themeStyle\(info\?\.theme\)"/, '配信者のデザイン')
  assert.match(t, /class="rcv-main" :class="\{ 'rcv-2'/)
  assert.match(t, /class="rcv-side"/)
  assert.match(t, /class="card rcv-head"/)
  assert.match(t, /class="rcv-content"/)
  assert.match(t, /class="card card-b rcv-save"/, 'PC の一括保存')
  assert.match(t, /class="rcv-bar hide-lg"/, '狭い画面の下の一括保存')
  assert.match(t, /class="rcv-grp" open/, '等級ごとの畳み')
})

test('受け取りページ: 今ある機能を残す（検索・目次・ガチャごとの保存・試着・排出率・記録・広告・自分の景品）', () => {
  const t = tpl('views/Receive.vue')
  for (const [re, what] of [
    [/v-model="q" type="search"/, '景品の検索'], [/class="toc"/, 'ガチャの目次'], [/class="btn quiet gsave"/, 'ガチャごとの保存'],
    [/@click="tryOn\(r\)"/, '指輪の試着'], [/rateOf\(g\.set_id\)/, '排出率'], [/@toggle="openHist"/, '抽選した記録'],
    [/name="hist-tab" value="pity"/, '記録の天井のタブ'], [/@click="loadRolls\(s, true\)"/, '記録のもっと見る'],
    [/<RcvBox sfx="-s"/, '自分の景品への案内（PC）'], [/<RcvBox sfx=""/, '自分の景品への案内（狭い画面）'],
  ] as const) assert.match(t, re, what)
  for (const n of ['wait', 'empty', 'rect', 'end']) assert.match(t, new RegExp(`<AdSlot[^>]* name="${n}"`), `広告の枠 ${n}`)
})

test('広告の枠: rect は PC の左の列、banner は本文の後ろ。プランで出さない時は枠ごと出さない', () => {
  const t = tpl('components/AdSlot.vue')
  assert.match(t, /v-if="on && !off"/)
  assert.match(t, /class="ad-slot"/)
  assert.match(t, /'300 × 250' : '320 × 100'/)
})

test('自分の景品への案内: ログイン中は追加、ログインなしは作成とログイン（作成のあと受け取りページに戻る）', () => {
  const t = tpl('components/RcvBox.vue')
  assert.match(t, /v-if="user"/)
  assert.match(t, /@click="\$emit\('add'\)"/)
  assert.match(t, /path: '\/signup', query: \{ next: route\.fullPath \}/)
  assert.match(t, /path: '\/login', query: \{ next: route\.fullPath \}/)
})

test('人ごとの受け取り・自分の景品の一覧: イベントごとのカードに景品の行', () => {
  const a = tpl('views/ReceiveAll.vue')
  assert.match(a, /<RcvTop \/>/)
  assert.match(a, /class="rcv-side"/)
  assert.match(a, /<MergedPrizes/)
  const m = tpl('components/MergedPrizes.vue')
  assert.match(m, /v-for="e in evs"[^>]*class="card"/)
  assert.match(m, /class="card-h"/)
  assert.match(m, /<ul class="rows">/)
  for (const w of ['を開く', 'をコピー', 'を試着', 'を保存']) assert.ok(m.includes(w), w)
})

test('自分の景品: PC は左に登録・配信者、右に検索と配信者ごとのカード。テーマ・表示の切り替え・外す を残す', () => {
  const t = tpl('views/MyPrizes.vue')
  assert.match(t, /<PubShell box class="themed" :style="themeStyle\(indexTheme\)"/)
  assert.match(t, /class="me2-grid"/)
  assert.match(t, /class="me2-side"/)
  assert.match(t, /class="me2-main"/)
  assert.match(t, /class="card me-side-card"/)
  assert.match(t, /class="me-mpick"/, '狭い画面の配信者の選択')
  assert.match(t, /class="card me-st"/)
  assert.match(t, /name="me-view" value="all"/)
  assert.match(t, /@click="remove\(l\)"/)
  assert.match(t, /pickIndex/, '一覧のデザイン')
})

test('ウォッチパーティー・短いリンク: 見出しのカードと真ん中のカード', () => {
  const w = tpl('views/Watch.vue')
  assert.match(w, /class="card rcv-head"/)
  assert.match(w, /class="card watch-now"/)
  assert.match(w, /aria-live="polite"/)
  const s = tpl('views/ShortLink.vue')
  assert.match(s, /class="auth"/)
  assert.match(s, /class="spin"/)
})

test('ログインなしのガチャ: 下のタブの分だけ下の規約を上げる。書き出し・読み込み・履歴の CSV を残す', () => {
  const l = tpl('views/LocalList.vue')
  assert.match(l, /<PubShell class="has-tabs">/)
  assert.match(l, /@click="exportFile"/)
  assert.match(l, /@change="importFile"/)
  assert.match(l, /@click="create\(t\.id\)"/)
  const h = tpl('views/LocalHistory.vue')
  assert.match(h, /<PubShell class="has-tabs">/)
  assert.match(h, /toCsv\(rows, tagRank\)/)
  assert.match(h, /historyCsv\(rows\)/)
})

test('公開ページの CSS は styles/public.css の .pub の中だけに効かせる', () => {
  const css = read('styles/public.css').replace(/\/\*[\s\S]*?\*\//g, '')
  const sels = [...css.matchAll(/(^|})\s*([^{}@]+)\{/g)].map((m) => m[2].trim()).filter((s) => s && !/^(from|to|\d+%)$/.test(s))
  const loose = sels.filter((s) => s.replace(/\([^()]*\)/g, '()').split(',').some((x) => !/^\.pub\b|^\.pub-top\b|^\.pub-page\b|^\.pub-foot\b|^\.foot-links\b/.test(x.trim())))
  assert.deepEqual(loose, [])
})

test('受け取りページの上のバー: 狭い画面は重複する自分の景品へボタンを隠し、ログインは元の画面へ戻る', () => {
  const src = read('components/RcvTop.vue')
  const t = tpl('components/RcvTop.vue')
  assert.match(src, /import \{ loginTo \} from '\.\.\/domain\/auth\.ts'/)
  assert.match(t, /<RouterLink class="logo" to="\/me"/)
  assert.match(t, /<RouterLink class="btn quiet hide-sm" to="\/me"/)
  assert.match(t, /<RouterLink v-else class="btn" :to="loginTo\(route\.fullPath\)">ログイン<\/RouterLink>/)
})

// 受け取りページの「受け取る人」の名前は、件数の列に幅を取られて切れないように残りの幅を使う（2026-11-28 テスト版で 5 文字でも切れていた）
test('受け取りページ: 受け取る人の名前の列は残りの幅、景品は件数だけ', () => {
  assert.match(read('styles/public.css'), /\.pub \.rcv-sum \{ display: grid; grid-template-columns: minmax\(0, 1fr\) auto;/)
  assert.match(read('views/Receive.vue'), /<span class="small muted">景品<\/span><strong class="num od-nowrap">\{\{ total\.toLocaleString\('ja-JP'\) \}\} 件<\/strong>/)
})

// #401: 公開イベントの見出しの下の 1 文（配信者名）は、切れ目の無い長い名前でも折り返して全文を見せる（はみ出すと 390px で横に 188px 出ていた）
test('見出しの下の 1 文は切れ目の無い長い名前でも折り返す', () => {
  assert.match(read('style.css'), /\n\.ph-lead \{[^}]*overflow-wrap: anywhere;/)
  assert.match(tpl('views/PublicProject.vue'), /<p v-if="page\?\.streamer_name" class="ph-lead">/)
})
