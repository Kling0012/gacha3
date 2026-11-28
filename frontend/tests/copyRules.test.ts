// 画面の文と見せ方の作り直し（利用者 2026-11-27 10:42「レイアウトをそろえる。強調したい所、タイトルとして見せる所をはっきり。
// 長文でなく短文で分かりやすく。すぐ見るべき所・やるべきことが分かるように」）。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { dashTodos } from '../src/domain/dashTodos.ts'

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')
const tpl = (p: string) => (read(p).match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '').replace(/<!--[\s\S]*?-->/g, '')

// 配信者の主な画面（ホーム・プロジェクト・ガチャ設定・景品・参加者・メンバー・履歴・受け取り・設定・プラン）
const MAIN = [
  'views/account/ProjectList.vue', 'views/project/Dashboard.vue', 'views/project/ProjectSection.vue', 'components/account/SetsTab.vue',
  'views/account/SetEdit.vue', 'components/account/FilesTab.vue', 'components/account/TargetsTab.vue', 'views/people/People.vue',
  'components/account/HistoryTab.vue', 'views/Receive.vue', 'views/account/AccountSettings.vue', 'views/account/Plan.vue',
]

test('主な画面のボタン・見出しに話し言葉の動詞を使わない', () => {
  const bad: string[] = []
  for (const f of MAIN) {
    // ガチャ設定のレアリティの欄は別の担当（2026-11-27 11:06 連絡、ガチャごとのレアリティ）なので数えない
    const t = tpl(f).replace(/<summary>レアリティ[\s\S]*?<\/details>/, '')
    for (const w of ['消す<', '変える<', '決める<', '>作る<', '>やめる<', '直せます', '新しく作る<', '作って追加']) if (t.includes(w)) bad.push(`${f}: ${w}`)
  }
  assert.deepEqual(bad, [])
})

// 文体（利用者 2026-11-28 19:59「A で」: 画面の文体はモックに合わせる）。説明の文は です・ます、見出し・ボタン・ラベルは体言止め（句読点なし）。
// 括弧の補足を使わないのは noParens.test.ts。2026-11-27 の「主な画面に です・ます を使わない」はこれで置き換え。
const SRC = fileURLToPath(new URL('../src/', import.meta.url))
const allFiles = (d: string, ext: RegExp): string[] => readdirSync(d).flatMap((n) => { const p = join(d, n); return statSync(p).isDirectory() ? allFiles(p, ext) : ext.test(n) ? [p] : [] })
const rel = (f: string) => f.slice(SRC.length).split(sep).join('/')
const POLITE = /(ます|ません|ください|です|でした|ました|ましょう)$/
// 「。」で区切った文のうち、です・ます で終わらない物。ガイドの強調の ** は書式なので外して見る
const plainSentences = (text: string) => text.split('。').slice(0, -1).map((x) => x.replace(/\*\*/g, '').trim()).filter((x) => x && /[ぁ-ん]/.test(x) && !POLITE.test(x))
const templateText = (f: string) => (readFileSync(f, 'utf8').match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '').replace(/<!--[\s\S]*?-->/g, '')
const scriptLiterals = (code: string) => (code.replace(/\/\*[\s\S]*?\*\//g, '').split('\n').map((l) => l.replace(/(^|\s)\/\/.*$/, '')).join('\n').match(/'[^'\n]*'|`[^`\n]*`/g) ?? []).map((l) => l.slice(1, -1))
// ホームの大きな見出しの一言（モックの .hero の h1）はモックの文のまま
const HERO = 'views/Top.vue'

test('説明の文は です・ます: 「。」で終わる文は です・ます で終える（画面の文・ガイド・ホーム）', () => {
  const bad: string[] = []
  for (const f of allFiles(SRC, /\.vue$/)) {
    let t = templateText(f)
    if (rel(f) === HERO) t = t.replace(/<h1[\s\S]*?<\/h1>/, '')
    const text = t.replace(/<[^>]*>/g, '\n').replace(/\{\{[\s\S]*?\}\}/g, '…')
    for (const seg of text.split('\n')) for (const x of plainSentences(seg)) bad.push(`${rel(f)}: ${x.slice(-40)}。`)
  }
  for (const f of allFiles(SRC, /\.(ts|vue)$/)) {
    if (rel(f) === 'api/mock.ts') continue
    let code = readFileSync(f, 'utf8')
    if (f.endsWith('.vue')) code = code.match(/<script[^>]*>([\s\S]*?)<\/script>/)?.[1] ?? ''
    for (const lit of scriptLiterals(code)) for (const x of plainSentences(lit)) bad.push(`${rel(f)}: ${x.slice(-40)}。`)
  }
  assert.deepEqual(bad, [])
})

test('見出し・ボタン・ラベルは体言止め: 句点と です・ます を使わない', () => {
  const bad: string[] = []
  for (const f of allFiles(SRC, /\.vue$/)) {
    let t = templateText(f)
    if (rel(f) === HERO) t = t.replace(/<h1[\s\S]*?<\/h1>/, '')
    for (const m of t.matchAll(/<(h[1-4]|button|label|th|legend)\b[^>]*>([\s\S]*?)<\/\1>/g)) {
      const x = m[2].replace(/<[^>]*>/g, ' ').replace(/\{\{[\s\S]*?\}\}/g, '…').replace(/\s+/g, ' ').trim()
      if (/。|(です|ます|ません|ください)$/.test(x)) bad.push(`${rel(f)} <${m[1]}>: ${x.slice(0, 60)}`)
    }
  }
  assert.deepEqual(bad, [])
})

// 新しい見出し（2026-11-28 のデザイン）は .ph: 左に h1 と下の 1 文（.ph-lead）、右に主な操作（.ph-acts）。
// まだ移植していない画面は、移植するまで今の帯（イベント名は .sub、主な操作は .acts）のまま
test('見出しの形はそろえる: 新しい見出しは .ph（.ph-lead・.ph-acts）、移植前の帯はイベント名が .sub・主な操作が .acts', () => {
  const css = read('style.css')
  assert.match(css, /\n\.ph \{[^}]*display: flex;[^}]*flex-wrap: wrap;/)
  assert.match(css, /\n\.ph-lead \{[^}]*--color-muted-foreground/)
  assert.match(css, /\n\.ph-acts \{[^}]*display: flex;/)
  assert.match(css, /\.bar h1 \.sub \{/)
  assert.match(css, /\.bar \.acts \{/)
  assert.match(tpl('views/project/ProjectSection.vue'), /<span v-if="project" class="sub">/)
  assert.match(tpl('views/project/ProjectSection.vue'), /id="bar-acts" class="acts"/)
  // ガチャの作成は見出しの帯の右（表の下の全幅の枠ボタンにしない）
  assert.match(tpl('components/account/SetsTab.vue'), /<Teleport[^>]*to="#bar-acts"[\s\S]*?新しいガチャ/)
  // イベント一覧・ダッシュボードは新しい見出し: 主な操作は .ph-acts（モック 2026-11-28）
  assert.match(tpl('views/account/ProjectList.vue'), /class="ph-acts"[\s\S]*?新しいイベント/)
  assert.match(tpl('views/project/Dashboard.vue'), /class="ph-acts"[\s\S]*?ガチャを回す/)
})

// 配信者の画面は枠の本体（.app-body）が左端と幅を持つ。画面ごとに中央寄せで左端が動かない（2026-11-28 の枠）
test('配信者の画面は左端と幅を本体でそろえ、節の見出しは本文の色の太字', () => {
  const css = read('style.css')
  assert.match(css, /\n\.app-body \{[^}]*max-width: 1360px;[^}]*margin: 0 auto;/)
  assert.match(css, /\n\.app-body \.page \{[^}]*max-width: none;[^}]*margin: 0;/)
  assert.doesNotMatch(css, /\.with-side/)
  assert.match(tpl('App.vue'), /<StreamerNav v-if="shell"[^>]*><RouterView \/><\/StreamerNav>/)
  assert.match(css, /^h2 \{[^}]*font-weight: 700;[^}]*color: var\(--color-foreground\);/m)
})

test('参加者・メンバーの追加は一覧の上', () => {
  const t = tpl('components/account/TargetsTab.vue')
  assert.ok(t.indexOf('参加者を追加') < t.indexOf('v-else-if="shown.length" class="pe-rows"'))
  const p = tpl('views/people/People.vue')
  assert.ok(p.indexOf('参加者を追加') < p.indexOf('v-else-if="shown.length" class="pe-rows"'))
})

const D = (o: Partial<{ active: number; draft: number; unopened: number; out: number }>) => ({ sets: { active: o.active ?? 0, draft: o.draft ?? 0 }, unopened: o.unopened ?? 0, out_of_stock: o.out ?? 0 })

test('対応が必要: 0 件の物は出さず、急ぐ順に並べる', () => {
  assert.deepEqual(dashTodos(1, D({ active: 1 })), [])
  assert.deepEqual(dashTodos(3, D({ active: 2, draft: 1, unopened: 4, out: 2 })).map((t) => [t.key, t.count, t.to]), [
    ['stock', '2 件', '/files'], ['unopened', '4 人', '/p/3/targets'], ['draft', '1 件', '/p/3/sets'],
  ])
})

test('対応が必要: ガチャが無ければ作成へ案内', () => {
  const t = dashTodos(5, D({}))
  assert.equal(t.length, 1)
  assert.equal(t[0].key, 'none'); assert.equal(t[0].action, 'ガチャを作成'); assert.equal(t[0].to, '/p/5/sets')
})
