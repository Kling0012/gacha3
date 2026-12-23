// 受け取りページの音声・動画（#386）。再生の部品は SFC をその場で組み立て、DOM の代わりの小さい描画先に載せて確かめる
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { compileScript, parse } from '@vue/compiler-sfc'
import { createRenderer, h, nextTick } from 'vue'
import { kindFromMime, kindOfFile } from '../src/domain/prizeKind.ts'
import { groupItems, mediaOf } from '../src/domain/receive.ts'

test('種類の推定: 音声と動画は mime から（読み込まずに決まる）', async () => {
  assert.equal(kindFromMime('audio/mpeg'), 'voice')
  assert.equal(kindFromMime('video/mp4'), 'video')
  assert.equal(kindFromMime('image/png'), null)
  assert.equal(kindFromMime(null), null)
  assert.equal(await kindOfFile(new Blob(['x'], { type: 'audio/mpeg' })), 'voice')
  assert.equal(await kindOfFile(new Blob(['x'], { type: 'video/webm' })), 'video')
  assert.equal(await kindOfFile(new Blob(['x'], { type: 'application/zip' })), null)
})

test('再生・表示ボタンを出す行: mime が音声・動画・表示可能な画像、または種類が音声・動画', () => {
  assert.equal(mediaOf(null, 'audio/mpeg'), 'voice')
  assert.equal(mediaOf('other', 'video/mp4'), 'video')
  assert.equal(mediaOf('voice', 'application/octet-stream'), 'voice')
  for (const m of ['image/png', 'image/jpeg', 'image/webp', 'image/gif', 'image/avif', 'image/bmp', 'IMAGE/PNG; charset=utf-8']) {
    assert.equal(mediaOf(null, m), 'image', m)
  }
  assert.equal(mediaOf(null, 'image/svg+xml'), null)
  assert.equal(mediaOf(null, 'image/tiff'), null)
  assert.equal(mediaOf('wallpaper', null), null)
})

interface Node { tag: string; props: Record<string, unknown>; children: Node[]; text: string; parent: Node | null; canPlayType: (m: string) => string }
const node = (tag: string, text = ''): Node => ({ tag, props: {}, children: [], text, parent: null, canPlayType: (m) => (m === 'audio/mpeg' ? 'probably' : '') })
const { createApp } = createRenderer<Node, Node>({
  createElement: (t) => node(t), createText: (t) => node('#text', t), createComment: () => node('#comment'),
  setText: (n, t) => { n.text = t }, setElementText: (n, t) => { n.children = [node('#text', t)] },
  patchProp: (n, k, _o, v) => { n.props[k] = v },
  insert: (c, p, anchor) => { c.parent = p; const i = anchor ? p.children.indexOf(anchor) : -1; if (i < 0) p.children.push(c); else p.children.splice(i, 0, c) },
  remove: (c) => { const p = c.parent; if (p) p.children.splice(p.children.indexOf(c), 1) },
  parentNode: (n) => n.parent, nextSibling: (n) => n.parent?.children[n.parent.children.indexOf(n) + 1] ?? null,
})
const all = (n: Node): Node[] => [n, ...n.children.flatMap(all)]
const textOf = (n: Node) => all(n).map((x) => x.text).join('')

async function mountPlayer(props: Record<string, unknown>) {
  const sfc = parse(readFileSync(new URL('../src/components/MediaPlayer.vue', import.meta.url), 'utf8'))
  const code = compileScript(sfc.descriptor, { id: 'mp', inlineTemplate: true }).content.replaceAll(/from (['"])vue\1/g, `from '${import.meta.resolve('vue')}'`)
  const file = join(mkdtempSync(join(tmpdir(), 'mp-')), 'MediaPlayer.ts')
  writeFileSync(file, code)
  const C = (await import(pathToFileURL(file).href)).default
  const root = node('root')
  let saved = 0
  createApp({ render: () => h(C, { ...props, onSave: () => { saved++ } }) }).mount(root)
  await nextTick()
  const find = (tag: string) => all(root).find((x) => x.tag === tag)
  return { root, find, saved: () => saved }
}

test('部品: 音声は audio controls、動画は video controls playsinline', async () => {
  const a = await mountPlayer({ kind: 'voice', mime: 'audio/mpeg', src: '/a' })
  assert.equal(a.find('audio')!.props.src, '/a')
  assert.ok('controls' in a.find('audio')!.props)
  assert.equal(a.find('video'), undefined)
  const src = readFileSync(new URL('../src/components/MediaPlayer.vue', import.meta.url), 'utf8')
  assert.match(src, /<video[^>]*controls[^>]*playsinline/)
})

test('部品: canPlayType が空なら部品を出さず、案内とダウンロードのボタン', async () => {
  const p = await mountPlayer({ kind: 'video', mime: 'video/x-flv', src: '/v' })
  assert.equal(p.find('video'), undefined)
  assert.match(textOf(p.root), /この形式はここでは再生できません/)
  const btn = p.find('button')!
  assert.match(textOf(btn), /ダウンロード/)
  ;(btn.props.onClick as () => void)()
  assert.equal(p.saved(), 1)
})

test('部品: 読み込みの error が起きたら部品を消して案内に替える', async () => {
  const p = await mountPlayer({ kind: 'voice', mime: 'audio/mpeg', src: '/broken' })
  ;(p.find('audio')!.props.onError as () => void)()
  await nextTick()
  assert.equal(p.find('audio'), undefined)
  assert.match(textOf(p.root), /この形式はここでは再生できません/)
})

test('部品: 画像は img とダウンロードのボタンを出し、error で案内に替える', async () => {
  const p = await mountPlayer({ kind: 'image', mime: 'image/png', src: '/img/1', label: 'スタンプ.png' })
  const img = p.find('img')!
  assert.equal(img.props.src, '/img/1')
  assert.equal(img.props.alt, 'スタンプ.png')
  assert.equal(p.find('audio'), undefined)
  assert.equal(p.find('video'), undefined)
  const btn = p.find('button')!
  assert.match(textOf(btn), /ダウンロード/)
  ;(btn.props.onClick as () => void)()
  assert.equal(p.saved(), 1)
  ;(img.props.onError as () => void)()
  await nextTick()
  assert.equal(p.find('img'), undefined)
  assert.match(textOf(p.root), /この画像はここでは表示できません/)
  ;(p.find('button')!.props.onClick as () => void)()
  assert.equal(p.saved(), 2)
})

test('部品: 画像の src が空なら読み込み前に案内とダウンロードを出す', async () => {
  const p = await mountPlayer({ kind: 'image', mime: 'image/png', src: '', label: '空.png' })
  assert.equal(p.find('img'), undefined)
  assert.match(textOf(p.root), /この画像はここでは表示できません/)
  assert.ok(p.find('button'))
})

test('受け取りページ: 再生・表示の部品は押した行にだけ出す', () => {
  const t = readFileSync(new URL('../src/views/Receive.vue', import.meta.url), 'utf8')
  assert.match(t, /<MediaPlayer v-if="playing === r\.key"/)
  assert.match(t, /を再生/)
  assert.match(t, /を表示/)
  assert.match(t, /'eye'/)
  assert.doesNotMatch(t, /<(audio|video|img)[\s>]/)
})

test('まとめた一覧（MergedPrizes）: 再生・表示・イベントへのリンク・イベントごとの ZIP 保存を持ち、無効リンクは除外する', () => {
  const t = readFileSync(new URL('../src/components/MergedPrizes.vue', import.meta.url), 'utf8')
  assert.match(t, /<MediaPlayer v-if="playing === r\.key && media\(r\)"/)
  assert.match(t, /!r\.dead \? mediaOf\(r\.kind, r\.mime\) : null/)
  assert.match(t, /<RouterLink v-if="!e\.dead"[^>]*:to="`\/dl\/\$\{encodeURIComponent\(e\.token\)\}`"/)
  assert.match(t, /api\.downloadZip\(token\)/)
  assert.match(t, /v-else-if="e\.hasFiles"/)
  assert.doesNotMatch(t, /<(audio|video|img)[\s>]/)
})

test('モックの mediaUrl: image/* ファイルには画像の data URI を返す', async () => {
  const s = readFileSync(new URL('../src/api/mock.ts', import.meta.url), 'utf8')
  assert.match(s, /f\?\.mime_type\?\.startsWith\('image\/'\)/)
  assert.match(s, /data:image\/svg\+xml;charset=utf-8,/)
})

test('同じファイルを別の等級で当てた行は別々に再生する（行のキーが重ならない）', () => {
  const f = (tag_id: number, tag_name: string) => ({ id: 1, original_name: 'v.mp3', file_size: 1, mime_type: 'audio/mpeg', won_at: null, gacha_set_name: 'S', gacha_set_id: 1, tag_id, tag_name, is_common: false, added_at: null })
  const keys = groupItems({ target_name: 'A', is_archived: false, files: [f(1, 'SR'), f(2, 'SSR')], text_entries: [], common_files: [], common_text_entries: [], total_files: 1, total_size: 1 })[0].rows.map((r) => r.key)
  assert.equal(new Set(keys).size, 2)
})
