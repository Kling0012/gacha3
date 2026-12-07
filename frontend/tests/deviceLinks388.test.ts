// 端末の所持一覧（#388）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { asMyLink, deviceOnly, deviceRecord, reloadKey } from '../src/domain/deviceLinks.ts'
import { filterKind, kindsOf } from '../src/domain/prizeKind.ts'
import type { DLPage, DownloadInfo } from '../src/api/types.ts'

const base = { gacha_set_name: '夜ガチャ', gacha_set_id: 1, tag_id: 1, tag_name: 'SR', won_at: '2026-12-01T00:00:00Z', is_common: false, added_at: null }
const info: DownloadInfo = { target_name: 'A', is_archived: false, project_name: 'イベント', streamer_name: '配信者X' }
const page: DLPage = {
  target_name: 'A', is_archived: false, total_files: 2, total_size: 30,
  files: [{ ...base, id: 1, original_name: 'v.mp3', file_size: 10, mime_type: 'audio/mpeg' }],
  common_files: [{ ...base, id: 2, original_name: 'w.png', file_size: 20, mime_type: 'image/png', item_kind: 'wallpaper', won_at: null, added_at: '2026-12-02T00:00:00Z', gacha_set_name: null }],
  text_entries: [{ ...base, id: 3, original_name: '限定リンク', text_content: 'https://example.com/secret' }],
  common_text_entries: [],
  pending_entries: [{ ...base, id: -4, original_name: '色紙' }],
}

test('記録: 景品は全部（テキスト・準備中も）。中身と本文は残さない', () => {
  const r = deviceRecord('example-token', info, page, '2026-12-08T00:00:00Z')
  assert.deepEqual([r.token, r.streamer, r.event, r.target, r.savedAt], ['example-token', '配信者X', 'イベント', 'A', '2026-12-08T00:00:00Z'])
  assert.deepEqual(r.items.map((i) => i.name), ['v.mp3', 'w.png', '限定リンク', '色紙'])
  assert.deepEqual(r.items[0], { name: 'v.mp3', tag: 'SR', kind: 'voice', mime: 'audio/mpeg', size: 10, gacha: '夜ガチャ', at: '2026-12-01T00:00:00Z' })
  assert.equal(r.items[1].kind, 'wallpaper')
  assert.equal(r.items[1].at, '2026-12-02T00:00:00Z')
  assert.doesNotMatch(JSON.stringify(r), /example\.com\/secret/)
})

test('重なり: 同じトークンはアカウントの方を出す（無効なアカウントの行でも）', () => {
  const d = ['a', 'b', 'c'].map((t) => deviceRecord(t, info, page, '2026-12-08T00:00:00Z'))
  assert.deepEqual(deviceOnly(d, [{ token: 'a' }, { token: 'c' }]).map((x) => x.token), ['b'])
  assert.deepEqual(deviceOnly(d, []).map((x) => x.token), ['a', 'b', 'c'])
})

test('アカウントの一覧に足す形: id は負、無効な記録は開けない', () => {
  const r = deviceRecord('t', info, page, '2026-12-08T00:00:00Z')
  const ok = asMyLink(r, 0, '/dl/t')
  assert.deepEqual([ok.id, ok.status, ok.dl_url, ok.device, ok.file_count], [-1, 'ok', '/dl/t', r, 4])
  const ng = asMyLink({ ...r, invalid: true }, 1, '/dl/t')
  assert.deepEqual([ng.id, ng.status, ng.dl_url], [-2, 'rotated', null])
})

test('絞り込み: 今ある種類だけ。種類の無い物はその他', () => {
  assert.deepEqual(kindsOf(['video', 'voice', null, 'voice']), ['voice', 'video', 'other'])
  assert.deepEqual(kindsOf([]), [])
  assert.equal(filterKind(null), 'other')
})

test('端末の記録はサーバーへ送らない', () => {
  const s = readFileSync(new URL('../src/domain/deviceLinks.ts', import.meta.url), 'utf8')
  assert.doesNotMatch(s, /fetch\(|api\.|sendBeacon|XMLHttpRequest/)
})

test('景品の一覧: 端末の記録が無効と分かっても全件を読み直さない', () => {
  const [a, b] = ['a', 'b'].map((t) => deviceRecord(t, info, page, '2026-12-08T00:00:00Z'))
  const before = reloadKey([asMyLink(a, 0, '/dl/a'), asMyLink(b, 1, '/dl/b')])
  assert.equal(reloadKey([asMyLink(a, 0, '/dl/a'), asMyLink({ ...b, invalid: true }, 1, '/dl/b')]), before)
  assert.notEqual(reloadKey([asMyLink(a, 0, '/dl/a')]), before)
})

test('景品の一覧: アカウントの行の状態が変わった時と、端末の行から替わった時は読み直す', () => {
  const r = deviceRecord('a', info, page, '2026-12-08T00:00:00Z')
  const acct = { id: 1, token: 'a', project_name: 'e', streamer_name: 's', target_name: 't', file_count: 1, dl_url: '/dl/a', status: 'ok' as const }
  assert.notEqual(reloadKey([acct]), reloadKey([{ ...acct, status: 'rotated', dl_url: null }]))
  assert.notEqual(reloadKey([acct]), reloadKey([asMyLink(r, 0, '/dl/a')]))
})

test('アカウントから外したリンクは、端末の記録も削除して一覧に戻さない', () => {
  const s = readFileSync(new URL('../src/views/MyPrizes.vue', import.meta.url), 'utf8')
  const account = s.slice(s.indexOf('await api.removeMyLink(l.id)'), s.indexOf("toast('外しました')"))
  assert.match(account, /removeDeviceLink\(l\.token\)/)
  assert.ok(account.indexOf('loadDevice()') < account.indexOf('account.value ='), '端末の行が一瞬も戻らない順')
})

test('景品の一覧: 同じファイルを別の等級・ガチャで得ても行のキーを分ける', () => {
  const s = readFileSync(new URL('../src/components/MergedPrizes.vue', import.meta.url), 'utf8')
  assert.match(s, /f\.is_common \? 'c' : 'f'/)
  assert.match(s, /f\.gacha_set_id \?\? ''\}:\$\{f\.tag_id \?\? ''\}/)
  assert.match(s, /t\.is_common \? 'ct' : 't'/)
})

test('景品の一覧: 同じファイルを別の等級・ガチャで得ても行のキーを分ける', () => {
  const s = readFileSync(new URL('../src/components/MergedPrizes.vue', import.meta.url), 'utf8')
  assert.match(s, /f\.is_common \? 'c' : 'f'/)
  assert.match(s, /f\.gacha_set_id \?\? ''\}:\$\{f\.tag_id \?\? ''\}/)
})

test('景品の一覧: 同じイベントのリンクが並んでも、領域の名前はメンバー名で分かれる', () => {
  const s = readFileSync(new URL('../src/components/MergedPrizes.vue', import.meta.url), 'utf8')
  assert.match(s, /<section v-for="e in evs"[^>]*:aria-labelledby="`ra-\$\{e\.token\} ra-w-\$\{e\.token\}`"/)
  assert.match(s, /<span :id="`ra-w-\$\{e\.token\}`" class="sr-only">\{\{ e\.who \}\}<\/span>/)
  assert.match(s, /who = l\.target_name/, '読めたリンクの行')
  assert.match(s, /who: l\.target_name, dead: true/, '無効になったリンクの行')
})
