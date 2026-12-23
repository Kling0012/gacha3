// WCAG 2.2 SC 1.4.4 Resize Text: 文字トークンを rem にし、札・手順番号・詳細行が 200% 文字拡大で切れないようにする
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')
const rule = (css: string, sel: string) => {
  const idx = css.indexOf(`\n${sel} {`)
  assert.ok(idx >= 0, `${sel} が見つかる`)
  return css.slice(idx, css.indexOf('}', idx) + 1)
}

test('グローバルの文字トークン --text-xs〜--text-3xl は 16px 基準の rem で定義する', () => {
  const css = read('style.css')
  const expected: Record<string, string> = {
    '--text-xs': '0.75rem',
    '--text-sm': '0.875rem',
    '--text-md': '1rem',
    '--text-lg': '1.125rem',
    '--text-xl': '1.5rem',
    '--text-2xl': '2rem',
    '--text-3xl': '2.5rem',
  }
  for (const [token, val] of Object.entries(expected)) {
    assert.match(css, new RegExp(`${token}:\\s*${val.replace('.', '\\.')};`), `${token} は ${val}`)
  }
})

test('見出しと数字の clamp() は px 上限や vw 単独にせず rem 基準で拡大できるようにする', () => {
  const checks: Array<[string, string]> = [
    ['style.css', '.ph h1'],
    ['styles/people.css', '.pe-stat-n'],
    ['styles/events.css', '.ev-stat-n'],
    ['styles/public.css', '.pub .hero h1'],
    ['styles/public.css', '.pub .auth-card h1'],
    ['views/Guide.vue', '.cover h1'],
  ]
  for (const [file, sel] of checks) {
    const r = rule(read(file), sel)
    const m = r.match(/font-size:\s*clamp\(([^;]+)\);/)
    assert.ok(m, `${file} ${sel} に clamp() がある`)
    assert.doesNotMatch(m![1], /\d+px/, `${file} ${sel} の clamp() に固定 px を使わない`)
    assert.match(m![1], /calc\([^;]*(rem|var\(--text-)/, `${file} ${sel} の推奨値に rem 基準を含める`)
  }
})

test('共有バッジ・札は固定 height: 24px を使わず min-height と line-height で伸縮し、.rar は縦に切らない', () => {
  const tags: Array<[string, string]> = [
    ['style.css', '.badge'],
    ['styles/gacha.css', '.gtag'],
    ['styles/gacha.css', '.rar'],
    ['styles/people.css', '.pe-tag'],
    ['styles/public.css', '.pub .tag'],
    ['styles/events.css', '.ev-tag'],
  ]
  for (const [file, sel] of tags) {
    const r = rule(read(file), sel)
    assert.doesNotMatch(r, /(?:^|[;\s])height:\s*24px/, `${file} ${sel} は固定 height: 24px を使わない`)
    assert.match(r, /min-height:\s*[0-9.]+rem/, `${file} ${sel} は rem の min-height を使う`)
    assert.match(r, /line-height:\s*[0-9.]+/, `${file} ${sel} は line-height を明示する`)
  }
  const rar = rule(read('styles/gacha.css'), '.rar')
  assert.doesNotMatch(rar, /overflow:\s*hidden/, '.rar で overflow: hidden による縦切れを起こさない')
  assert.match(rar, /max-width:\s*8em/, '.rar の最大幅は em 基準を保つ')
  assert.match(rar, /white-space:\s*normal/, '.rar は長い等級名を折り返せる')
})

test('手順番号の丸（.ev-step-n・.ac-step-n）は固定 28px でなく min-width・min-height・aspect-ratio で広がる', () => {
  for (const [file, sel] of [['styles/events.css', '.ev-step-n'], ['styles/account.css', '.ac-step-n']] as const) {
    const r = rule(read(file), sel)
    assert.doesNotMatch(r, /(?:^|[;\s])(width|height):\s*28px/, `${file} ${sel} に固定 28px を使わない`)
    assert.match(r, /min-width:\s*1\.75rem/, `${file} ${sel} に min-width: 1.75rem`)
    assert.match(r, /min-height:\s*1\.75rem/, `${file} ${sel} に min-height: 1.75rem`)
    assert.match(r, /aspect-ratio:\s*1/, `${file} ${sel} に aspect-ratio: 1`)
  }
})

test('景品詳細行（.ge-rs）と最近の抽選（.ev-draw .sub.num）は折り返して全文を表示できる', () => {
  const gers = rule(read('styles/gacha.css'), '.ge-rs')
  assert.match(gers, /white-space:\s*normal/)
  assert.match(gers, /overflow-wrap:\s*anywhere/)
  assert.doesNotMatch(gers, /white-space:\s*nowrap|text-overflow:\s*ellipsis|overflow:\s*hidden/)

  const evDrawSub = rule(read('styles/events.css'), '.item.ev-draw .sub.num')
  assert.match(evDrawSub, /white-space:\s*normal/)
  assert.match(evDrawSub, /overflow-wrap:\s*anywhere/)
  assert.match(evDrawSub, /overflow:\s*visible/)
})
