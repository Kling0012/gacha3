// デモ（mock.ts）の Discord: 配信者に 1 つ。pid なしで招待・カテゴリ・外す、人の詳細から送り先を変える・外す（2026-11-22）。
import { test } from 'node:test'
import assert from 'node:assert/strict'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

test('招待 → カテゴリ → 人の送り先 → 外す（pid なし）', async () => {
  await api.login({ email: 'demo@example.com', password: 'password1234' })
  let st = await api.discordState()
  assert.equal(st.enabled, true); assert.equal(st.guild, null)
  assert.match(st.invite_url!, /#\/discord\/callback\?code=demo/)
  await assert.rejects(api.discordChannels(), /招待/)
  const r = await api.discordLink('demo', 'demo')
  assert.equal(r.project_id, null)
  st = await api.discordState()
  assert.equal(st.guild?.name, 'デモの特典サーバー'); assert.equal(st.can_create, false)
  await assert.rejects(api.saveDiscordSettings({ category_ids: ['51'] }))
  await api.saveDiscordSettings({ category_ids: ['50'] })
  assert.equal((await api.discordState()).can_create, true)
  assert.deepEqual((await api.discordChannels()).category_ids, ['50'])

  const person = (await api.listPeople())[0]
  assert.equal((await api.linkListenerChannel(person.id, { channel_id: '51' })).discord_channel_id, '51')
  assert.equal((await api.getPerson(person.id)).discord_channel_id, '51')
  await assert.rejects(api.linkListenerChannel(person.id, { channel_id: '999' }))
  const made = await api.linkListenerChannel(person.id, { create: true })
  assert.ok((await api.discordChannels()).channels.some((c) => c.id === made.discord_channel_id && c.parent_id === '50'))
  assert.equal((await api.linkListenerChannel(person.id, null)).discord_channel_id, null)
  assert.equal((await api.getPerson(person.id)).discord_channel_id, null)

  await api.linkListenerChannel(person.id, { channel_id: '52' })
  await api.discordUnlink()
  assert.equal((await api.discordState()).guild, null)
  assert.equal((await api.getPerson(person.id)).discord_channel_id, null)
})
