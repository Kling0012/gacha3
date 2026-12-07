// 受け取りページの配信者欄（#390）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { isHttpUrl, isTooLongUrl, PROFILE_LINK_ICON, profileLinkKind, profileLinkLabel } from '../src/domain/profile.ts'

const src = (f: string) => readFileSync(new URL(`../src/${f}`, import.meta.url), 'utf8')

test('リンクの種類をホストで見分ける', () => {
  assert.deepEqual([
    'https://web.iriam.app/s/user/example?uuid=example', 'https://iriam.com/', 'https://x.com/example', 'https://twitter.com/example',
    'https://www.youtube.com/@example', 'https://youtu.be/example', 'https://www.tiktok.com/@example',
    'https://discord.gg/example', 'https://discord.com/invite/example', 'https://www.amazon.co.jp/hz/wishlist/ls/example',
    'https://www.amazon.co.jp/dp/example', 'https://example.com/example',
  ].map(profileLinkKind), ['iriam', 'iriam', 'x', 'x', 'youtube', 'youtube', 'tiktok', 'discord', 'discord', 'wishlist', 'other', 'other'])
})

test('似た文字列のホストは種類にしない', () => {
  for (const u of ['https://notx.com/a', 'https://youtube.com.example.com/v', 'https://amazon.co.jp.example.com/wishlist/x',
    'https://www.amazon.example.com/hz/wishlist/x', 'https://x.com@example.com/']) assert.equal(profileLinkKind(u), 'other', u)
})

test('http と https だけをリンクにする', () => {
  assert.ok(isHttpUrl('https://example.com/') && isHttpUrl(' http://example.com '))
  for (const u of ['javascript:alert(1)', 'data:text/html,x', 'ftp://example.com/', 'example.com', '']) assert.ok(!isHttpUrl(u), u)
})

test('長さは保存する形で数える', () => {
  assert.ok(!isTooLongUrl('https://example.com/' + 'あ'.repeat(50)))
  assert.ok(isTooLongUrl('https://example.com/' + 'あ'.repeat(100)))
})

test('その他のリンクはホスト名で呼ぶ', () => {
  assert.equal(profileLinkLabel('https://www.example.com/a'), 'example.com')
  assert.equal(profileLinkLabel('https://x.com/a'), 'X')
})

test('種類ごとの絵は Icon.vue にある', () => {
  const icons = src('components/Icon.vue')
  for (const name of Object.values(PROFILE_LINK_ICON)) assert.match(icons, new RegExp(`^  ${name}: '`, 'm'), name)
})

test('見出しの部品: 何も無ければ名前の見出しだけ。外のリンクは noopener noreferrer', () => {
  const v = src('components/StreamerHead.vue')
  assert.match(v, /<component :is="heading" v-if="!profile" class="od-truncate">\{\{ name \}\}<\/component>/)
  assert.match(v, /target="_blank" rel="noopener noreferrer"/)
  assert.match(src('views/Receive.vue'), /<StreamerHead :name="info\.streamer_name \?\? '配信者'" :profile="info\.profile" \/>/)
  assert.match(src('views/account/Profile.vue'), /<StreamerHead [^>]*heading="p"/)
})
