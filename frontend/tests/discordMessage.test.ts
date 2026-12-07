// Discord の文面（#384）: 画面の見本はサーバーと同じ置き換え（対応表はサーバーの試験も読む）。模型の API も同じ決まり
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fillTemplate, previewOf } from '../src/domain/discordMessage.ts'

const table = JSON.parse(readFileSync(new URL('./fixtures/discordMessage.json', import.meta.url), 'utf8'))
for (const c of table.cases) test(`置き換え: ${c.name}`, () => assert.equal(fillTemplate(c.template, table.values, table.default), c.want))

test('見本: 受け取りリンクを送らない設定ならリンクは空', () => {
  assert.equal(previewOf('こちら #受け取りリンク#', false), 'こちら ')
  assert.match(previewOf('こちら #受け取りリンク#', true), /^こちら https:\/\//)
})

test('見本: 景品に装飾の記号を出さない。空の文面は既定の文面', () => {
  assert.equal(previewOf('#景品#', true), 'SSR 限定ボイス\n壁紙 ×2')
  assert.equal(previewOf('#受け取りリンク#', false), 'みるく さんのガチャの結果')
})

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})

test('模型の文面: 保存・空白は既定・1000 字超えは断る', async () => {
  const { api } = await import('../src/api/mock.ts')
  await api.login({ email: 'demo@example.com', password: 'password1234' })
  const pid = (await api.myProjects())[0].id
  assert.equal(await api.discordMessage(pid), null)
  assert.equal(await api.saveDiscordMessage(pid, '#リスナー名# さん'), '#リスナー名# さん')
  assert.equal(await api.discordMessage(pid), '#リスナー名# さん')
  assert.equal(await api.saveDiscordMessage(pid, '😀'.repeat(1000)), '😀'.repeat(1000))
  await assert.rejects(api.saveDiscordMessage(pid, 'あ'.repeat(1001)), /1000/)
  assert.equal(await api.saveDiscordMessage(pid, '  \n'), null)
})
