import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import {
  buildSetSwitchQuery,
  parseListenerParam,
  pickFallbackProjectId,
  resolveInitialListener,
} from '../src/domain/runHandoff.ts'

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')
const tpl = (p: string) => (read(p).match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '').replace(/<!--[\s\S]*?-->/g, '')

test('parseListenerParam: 正の整数だけを返す', () => {
  assert.equal(parseListenerParam('42'), 42)
  assert.equal(parseListenerParam(' 7 '), 7)
  assert.equal(parseListenerParam(['12', '34']), 12)
  assert.equal(parseListenerParam('0'), null)
  assert.equal(parseListenerParam('-5'), null)
  assert.equal(parseListenerParam('abc'), null)
  assert.equal(parseListenerParam('12.3'), null)
  assert.equal(parseListenerParam(''), null)
  assert.equal(parseListenerParam(null), null)
  assert.equal(parseListenerParam(undefined), null)
})

test('pickFallbackProjectId: 最後に開いた開催中イベントを優先し、無ければ先頭の開催中イベントを返す', () => {
  const projects = [
    { id: 1, status: 'archived' },
    { id: 2, status: 'active' },
    { id: 3, status: 'active' },
  ]
  assert.equal(pickFallbackProjectId(projects, 3), 3)
  assert.equal(pickFallbackProjectId(projects, 1), 2)
  assert.equal(pickFallbackProjectId(projects, 99), 2)
  assert.equal(pickFallbackProjectId(projects, null), 2)
  assert.equal(pickFallbackProjectId([{ id: 1, status: 'archived' }], 1), null)
  assert.equal(pickFallbackProjectId([], null), null)
})

test('resolveInitialListener: イベント参加中の Target を優先し、未参加なら l<id> の Person を返す', () => {
  const targets = [
    { id: 70, name: 'あかり', listener_id: 10 },
    { id: 71, name: 'れん', listener_id: null },
  ]
  const people = [
    { id: 10, name: 'あかり' },
    { id: 20, name: 'みお' },
  ]
  assert.deepEqual(resolveInitialListener(10, targets, people), { id: 70, name: 'あかり' })
  assert.deepEqual(resolveInitialListener(20, targets, people), { id: 'l20', name: 'みお' })
  assert.equal(resolveInitialListener(99, targets, people), null)
})

test('buildSetSwitchQuery: 選択中の参加者を listener クエリに保ち、解除時は外す', () => {
  assert.deepEqual(buildSetSwitchQuery({ foo: '1', listener: '5' }, 8, false), { foo: '1', listener: '8' })
  assert.deepEqual(buildSetSwitchQuery({ foo: '1' }, 8, false), { foo: '1', listener: '8' })
  assert.deepEqual(buildSetSwitchQuery({ foo: '1', listener: '5' }, null, false), { foo: '1' })
  assert.deepEqual(buildSetSwitchQuery({ foo: '1', listener: '5' }, null, true), { foo: '1', listener: '5' })
})

test('PersonDetail: run() は listener クエリを渡し、未参加時は開催中イベントへフォールバックする', () => {
  const sc = read('views/people/PersonDetail.vue')
  assert.match(sc, /gacha3-last-project/)
  assert.match(sc, /api\.myProjects\(\)/)
  assert.match(sc, /query:\s*\{\s*listener:\s*String\(props\.lid\)\s*\}/)
})

test('ProjectSection: /p/:pid/run の自動リダイレクトとガチャ選択リンクで route.query を引き継ぐ', () => {
  const s = read('views/project/ProjectSection.vue')
  assert.match(s, /useRoute/)
  assert.match(s, /router\.replace\(\{\s*path:\s*`\/p\/\$\{props\.pid\}\/g\/\$\{last\}\/run`,\s*query:\s*route\.query\s*\}\)/)
  assert.match(s, /router\.replace\(\{\s*path:\s*`\/p\/\$\{props\.pid\}\/g\/\$\{all\[0\]\.id\}\/run`,\s*query:\s*route\.query\s*\}\)/)
  assert.match(tpl('views/project/ProjectSection.vue'), /:to="\{\s*path:\s*`\/p\/\$\{pid\}\/g\/\$\{s\.id\}\/run`,\s*query:\s*route\.query\s*\}"/)
})

test('SetRun: route.query.listener から初期選択し、ガチャ切り替え時に参加者を引き継ぐ', () => {
  const s = read('views/account/SetRun.vue')
  assert.match(s, /useRoute/)
  assert.match(s, /parseListenerParam\(route\.query\.listener\)/)
  assert.match(s, /resolveInitialListener\(qlid,\s*targets\.value,\s*people\.value\)/)
  assert.match(s, /targetId\.value = match\.id/)
  assert.match(s, /name\.value = match\.name/)
  assert.match(s, /buildSetSwitchQuery\(route\.query,\s*lid\.value/)
})

test('TargetDetail: include_archived=true で取得し、アーカイブ時は読み取り専用表示にする', () => {
  const s = read('views/account/TargetDetail.vue')
  const t = tpl('views/account/TargetDetail.vue')
  assert.match(s, /api\.listTargets\(props\.pid,\s*true\)/)
  assert.match(t, /v-if="t\.is_archived" class="free-note pe-note"/)
  assert.match(t, /リンク停止中/)
  assert.match(t, /<section v-if="!t\.is_archived" class="card" aria-labelledby="cm-h">/)
  assert.match(t, /<details v-if="!t\.is_archived" class="card pe-fold">/)
  assert.match(t, /<section v-if="!t\.is_archived" class="card" aria-labelledby="mx-h">/)
})

test('Dashboard: 最近の抽選でアーカイブ済みの参加者にバッジを出す', () => {
  const t = tpl('views/project/Dashboard.vue')
  assert.match(t, /v-if="r\.target_archived" class="ev-tag">アーカイブ<\/span>/)
})
