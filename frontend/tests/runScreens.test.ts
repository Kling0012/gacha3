// ガチャ実行（アカウントの SetRun と端末の GachaRun）を新しいデザインのモック（docs/design/mock の viewRun、2026-11-28）に合わせる。
// モックの割り付けと、モックに無い今の機能が残っていることを見る
import { fileURLToPath } from 'node:url'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const SRC = fileURLToPath(new URL('../src/', import.meta.url))
const read = (p: string) => readFileSync(SRC + p, 'utf8')
const tpl = (p: string) => (read(p).match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '').replace(/<!--[\s\S]*?-->/g, '')

for (const f of ['views/account/SetRun.vue', 'views/GachaRun.vue']) {
  test(`${f}: 見出し・左の 3 枚・右の結果と直前・下の帯の順`, () => {
    const t = tpl(f)
    const at = (s: string) => { const i = t.indexOf(s); assert.ok(i > 0, s); return i }
    const order = ['class="ph"', '<h1>ガチャ実行</h1>', 'id="who-h"', 'id="cnt-h"', '配信中の設定', 'id="res-h"', 'class="actionbar"']
    order.reduce((prev, s) => { const i = at(s); assert.ok(i > prev, `${s} の位置`); return i }, 0)
    assert.match(t, /id="trial-sw"[^>]*role="switch"/, 'テストモードはスイッチ')
    assert.match(t, /class="trial-bar" role="status"/, 'テストモードの帯')
    assert.match(t, /<option value="rich">/, '演出の「強め」を残す')
    assert.match(t, /value="comp"/, 'コンプを残す')
    assert.match(t, /配ポス特典/, '配ポス特典を残す')
    assert.match(t, /x\.isNew && !shown\.trial/, 'テスト抽選に NEW は付けない')
  })
}

test('SetRun: ガチャの選択・直前の一覧・モックに無い機能の置き場所', () => {
  const t = tpl('views/account/SetRun.vue')
  assert.match(t.slice(0, t.indexOf('</header>')), /class="field run-gp"[\s\S]*<select/, '右上のガチャの選択')
  const hist = t.indexOf('id="hist-h"')
  assert.ok(hist > t.indexOf('id="res-h"'), '直前に抽選した は結果の下')
  assert.match(t.slice(hist), /受け取りリンクをコピー[\s\S]*showRow\(d\)/, '直前の行に再送と結果')
  // 天井の選択は結果の列、送り先は新規追加の横、ウォッチパーティーは配信中の設定、結果の修正は結果の中
  const out = t.indexOf('class="run-out"')
  assert.ok(t.indexOf('<PityChoices') > out)
  assert.ok(t.indexOf('<DiscordPick') > t.indexOf('id="who-h"') && t.indexOf('<DiscordPick') < t.indexOf('id="cnt-h"'))
  const sess = t.indexOf('配信中の設定')
  assert.ok(t.indexOf('<WatchShare') > sess && t.indexOf('<WatchShare') < out)
  assert.ok(t.indexOf('<ResultFix') > t.indexOf('id="res-h"') && t.indexOf('<ResultFix') < hist)
  assert.match(t, /pt から計算する/)
  assert.match(t, /残高から使う/)
  assert.match(t, /BUSY_TEXT/, '503 の押し直しの表示')
})

test('ListenerPicker: 名前を打つ前は札の一覧、打ったら見つかった人の札と「参加者に追加」', () => {
  const t = tpl('components/ListenerPicker.vue')
  assert.match(t, /名前で検索・新規追加/)
  assert.match(t, /v-for="g in shownGroups"/)
  assert.match(t, /class="pchip"[^>]*:aria-pressed/)
  assert.match(t, /v-for="x in g\.items"[\s\S]*?<span v-if="x\.sub" class="pchip-s">\{\{\s*x\.sub\s*\}\}<\/span><\/button>/, '一覧の札にも他イベントの補助ラベルを出す')
  assert.match(t, /v-for="x in matches\.slice\(0, MAX\)"[\s\S]*?<span v-if="x\.sub" class="pchip-s">\{\{\s*x\.sub\s*\}\}<\/span><\/button>/, '検索の札にも補助ラベルを出す')
  assert.match(t, /を参加者に追加/)
  assert.match(t, /Discord のメンバー/, 'Discord の名前の候補を残す')
})

test('styles/run.css: テストモードの帯は上の固定の見出しの下に貼り付き、スマホ横では貼り付けない', () => {
  const css = read('styles/run.css')
  assert.match(css, /\.trial-bar \{ position: sticky; top: calc\(var\(--top-h\)/)
  assert.match(css, /@media \(max-height: 499px\) \{ \.trial-bar \{ position: static; \} \}/)
})

test('main.ts: 実行の画面の CSS を読み込む', () => {
  assert.match(read('main.ts'), /import '\.\/styles\/run\.css'/)
})
