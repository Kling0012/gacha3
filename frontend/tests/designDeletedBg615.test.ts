// #615 受け取りページのデザイン: 背景の画像を消した後に別のタブ（全体の既定・イベント）へ移ると、画面が最初に読んだ配色から消した画像を戻し、
// 保存が「背景の画像が見つかりません」(422) で失敗した。サーバーは消した時に保存してある配色から外す（#499）ので、画面の配色からも外す
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { DEFAULT_TOKENS, withoutBgImage, type ThemeTokens } from '../src/domain/theme.ts'

const loaded = () => ({
  default: { accent: '#111111', bg_image_id: 7 } as ThemeTokens,
  projects: { '5': { accent: '#222222', bg_image_id: 7 }, '6': { accent: '#333333', bg_image_id: 8 } } as Record<string, ThemeTokens>,
  can_theme: true,
})
// Design.vue の reset と同じ: そのタブの保存してある配色（無ければ全体の既定）から作り直す
const tabTokens = (s: ReturnType<typeof loaded>, scope: 'default' | number): ThemeTokens =>
  ({ ...DEFAULT_TOKENS, ...((scope === 'default' ? s.default : s.projects[String(scope)]) ?? (scope !== 'default' ? s.default : null) ?? {}) })

test('消した画像は、全体の既定にも各イベントの配色にも残らない（サーバーと同じく鍵ごと外す）', () => {
  const s = withoutBgImage(loaded(), 7)
  assert.deepEqual(s.default, { accent: '#111111' })
  assert.deepEqual(s.projects['5'], { accent: '#222222' })
  assert.equal(s.can_theme, true)
})

test('ほかの画像を背景にしている配色はそのまま', () => {
  const s = withoutBgImage(loaded(), 7)
  assert.deepEqual(s.projects['6'], { accent: '#333333', bg_image_id: 8 })
})

test('画像を消してからイベントのタブに移っても、消した画像は選ばれていない', () => {
  const s = withoutBgImage(loaded(), 7)
  assert.equal(tabTokens(s, 5).bg_image_id ?? null, null)
  assert.equal(tabTokens(s, 'default').bg_image_id ?? null, null)
  assert.equal(tabTokens({ ...s, projects: {} }, 9).bg_image_id ?? null, null) // 自分の配色の無いイベントは全体の既定から
})

test('全体の既定が無くても外せる', () => {
  assert.equal(withoutBgImage({ default: null, projects: {} }, 7).default, null)
})

test('画面は削除できた後に、読み込んである配色からも消した画像を外す', () => {
  const v = readFileSync(new URL('../src/views/account/Design.vue', import.meta.url), 'utf8')
  const fn = v.slice(v.indexOf('async function removeImage'), v.indexOf('</script>'))
  assert.match(fn, /state\.value = withoutBgImage\(state\.value, id\)/)
  assert.ok(fn.indexOf('deleteDesignImage') < fn.indexOf('withoutBgImage'))
})
