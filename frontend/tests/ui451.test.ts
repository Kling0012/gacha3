// #451: features は全部 false で始まる。/api/features を読み終わる前に features.value を見ない。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const src = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')
function before(t: string, a: string, b: string) {
  const i = t.indexOf(a), j = t.indexOf(b)
  assert.ok(i >= 0, `${a} が無い`)
  assert.ok(j >= 0, `${b} が無い`)
  assert.ok(i < j, `${a} が ${b} より先に来る`)
}

test('#451 ログインと安全: パスキーを見る前に featuresLoaded を待つ', () => {
  const v = src('views/account/Security.vue')
  assert.match(v, /import \{ features, featuresLoaded \} from '\.\.\/\.\.\/store\/features\.ts'/)
  before(v, 'await featuresLoaded', 'features.value.passkey')
})

test('#451 プラン: 契約を読む前に featuresLoaded を待つ', () => {
  const v = src('views/account/Plan.vue')
  assert.match(v, /import \{ features, featuresLoaded \} from '\.\.\/\.\.\/store\/features\.ts'/)
  before(v, 'await featuresLoaded', 'features.value.checkout')
})

test('#451 自分の景品: billing が後から true になっても索引のデザインを読む', () => {
  const v = src('views/MyPrizes.vue')
  assert.match(v, /watch\(\[user, \(\) => features\.value\.billing\]/)
  assert.match(v, /paid\.indexDesign\(\)/)
})

test('#451 カードの設定: サーバーの設定を見る前に featuresLoaded を待つ', () => {
  const t = src('store/cardPrefs.ts')
  assert.match(t, /import \{ features, featuresLoaded \} from '\.\/features\.ts'/)
  const loadPrefs = t.slice(t.indexOf('export async function loadPrefs'), t.indexOf('export async function saveSchedulePrefs'))
  before(loadPrefs, 'await featuresLoaded', 'features.value.billing')
  const opts = t.slice(t.indexOf('export async function cardOptions'))
  before(opts, 'await featuresLoaded', 'features.value.billing')
})
