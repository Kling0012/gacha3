// 音声・動画景品の WebVTT 字幕トラックと文字起こし（WCAG 2.2 SC 1.2.1 / 1.2.2）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { compileScript, parse } from '@vue/compiler-sfc'
import { createRenderer, h, nextTick } from 'vue'
import { groupItems } from '../src/domain/receive.ts'

interface Node { tag: string; props: Record<string, unknown>; children: Node[]; text: string; parent: Node | null; canPlayType: (m: string) => string }
const node = (tag: string, text = '', playable = new Set(['audio/mpeg', 'video/mp4'])): Node => ({
  tag, props: {}, children: [], text, parent: null,
  canPlayType: (m) => (playable.has(m) ? 'probably' : ''),
})

async function mountPlayer(props: Record<string, unknown>, playable = new Set(['audio/mpeg', 'video/mp4'])) {
  const { createApp } = createRenderer<Node, Node>({
    createElement: (t) => node(t, '', playable),
    createText: (t) => node('#text', t, playable),
    createComment: () => node('#comment', '', playable),
    setText: (n, t) => { n.text = t },
    setElementText: (n, t) => { n.children = [node('#text', t, playable)] },
    patchProp: (n, k, _o, v) => { n.props[k] = v },
    insert: (c, p, anchor) => { c.parent = p; const i = anchor ? p.children.indexOf(anchor) : -1; if (i < 0) p.children.push(c); else p.children.splice(i, 0, c) },
    remove: (c) => { const p = c.parent; if (p) p.children.splice(p.children.indexOf(c), 1) },
    parentNode: (n) => n.parent,
    nextSibling: (n) => n.parent?.children[n.parent.children.indexOf(n) + 1] ?? null,
  })
  const all = (n: Node): Node[] => [n, ...n.children.flatMap(all)]
  const textOf = (n: Node) => all(n).map((x) => x.text).join('')

  const sfc = parse(readFileSync(new URL('../src/components/MediaPlayer.vue', import.meta.url), 'utf8'))
  const code = compileScript(sfc.descriptor, { id: 'mpcap', inlineTemplate: true }).content.replaceAll(/from (['"])vue\1/g, `from '${import.meta.resolve('vue')}'`)
  const file = join(mkdtempSync(join(tmpdir(), 'mpcap-')), 'MediaPlayer.ts')
  writeFileSync(file, code)
  const C = (await import(pathToFileURL(file).href)).default
  const root = node('root', '', playable)
  createApp({ render: () => h(C, props) }).mount(root)
  await nextTick()
  const find = (tag: string) => all(root).find((x) => x.tag === tag)
  return { root, find, textOf: () => textOf(root) }
}

test('動画に captionUrl があるとき video 内に track kind="captions" default を描画する', async () => {
  const p = await mountPlayer({
    kind: 'video',
    mime: 'video/mp4',
    src: '/api/download/tok/file/1',
    captionUrl: '/api/download/tok/file/1/caption',
    captionLang: 'ja',
  })
  const video = p.find('video')
  assert.ok(video)
  const track = p.find('track')
  assert.ok(track)
  assert.equal(track.parent, video)
  assert.equal(track.props.kind, 'captions')
  assert.equal(track.props.src, '/api/download/tok/file/1/caption')
  assert.equal(track.props.srclang, 'ja')
  assert.equal(track.props.label, '日本語')
  assert.ok('default' in track.props)
})

test('captionUrl がない動画・音声では track を描画せず、transcript がなければ details も描画しない', async () => {
  const v = await mountPlayer({ kind: 'video', mime: 'video/mp4', src: '/v' })
  assert.equal(v.find('track'), undefined)
  assert.equal(v.find('details'), undefined)

  const a = await mountPlayer({ kind: 'voice', mime: 'audio/mpeg', src: '/a', transcript: '   ' })
  assert.equal(a.find('details'), undefined)
})

test('transcript がある音声・動画は details/summary(文字起こしを表示) を描画し、再生不可時にも残る', async () => {
  const a = await mountPlayer({
    kind: 'voice',
    mime: 'audio/mpeg',
    src: '/a',
    transcript: 'こんにちは\nいつもありがとう',
  })
  const details = a.find('details')
  const summary = a.find('summary')
  assert.ok(details && summary)
  assert.match(a.textOf(), /文字起こしを表示/)
  assert.match(a.textOf(), /こんにちは\nいつもありがとう/)

  // 再生不可形式 (failed = true) でも文字起こしは表示されたまま
  const failed = await mountPlayer({
    kind: 'video',
    mime: 'video/x-flv',
    src: '/flv',
    transcript: 'コーデック非対応でも読める文字起こし',
  })
  assert.equal(failed.find('video'), undefined)
  assert.ok(failed.find('details'))
  assert.match(failed.textOf(), /コーデック非対応でも読める文字起こし/)
})

test('MediaPlayer は v-html を使わずプレーンテキストとして文字起こしを描画する', () => {
  const src = readFileSync(new URL('../src/components/MediaPlayer.vue', import.meta.url), 'utf8')
  assert.doesNotMatch(src, /v-html/)
  assert.match(src, /white-space:\s*pre-wrap/)
})

test('groupItems は transcript / has_caption / caption_lang を RecvRow に引き継ぐ', () => {
  const groups = groupItems({
    target_name: 'A',
    is_archived: false,
    files: [{
      id: 10, original_name: 'clip.mp4', file_size: 1024, mime_type: 'video/mp4',
      item_kind: 'video', won_at: '2026-12-23T00:00:00Z', gacha_set_name: 'S', gacha_set_id: 1,
      tag_id: null, tag_name: null, is_common: false, added_at: null,
      transcript: 'テスト文字起こし', has_caption: true, caption_lang: 'ja',
    }],
    text_entries: [],
    common_files: [],
    common_text_entries: [],
    total_files: 1,
    total_size: 1024,
  })
  const row = groups[0].rows[0]
  assert.equal(row.transcript, 'テスト文字起こし')
  assert.equal(row.has_caption, true)
  assert.equal(row.caption_lang, 'ja')
})

test('Receive.vue は MediaPlayer に captionUrl / captionLang / transcript を渡す', () => {
  const src = readFileSync(new URL('../src/views/Receive.vue', import.meta.url), 'utf8')
  assert.match(src, /:caption-url="r\.has_caption \? api\.captionUrl\(token, r\.id\) : null"/)
  assert.match(src, /:caption-lang="r\.caption_lang"/)
  assert.match(src, /:transcript="r\.transcript"/)
})
