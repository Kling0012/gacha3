import { test } from 'node:test'
import assert from 'node:assert/strict'
import { setFromServer } from '../src/api/http.ts'

const prize = (extra: Record<string, unknown>) => ({ id: 1, gacha_set_id: 1, name: 'サイン色紙', weight: 1, is_lose: false, file_id: null, tag_id: null, created_at: '2026-11-22', ...extra })
const set = (prizes: unknown[]) => ({ id: 1, project_id: 1, name: 'S', draw_mode: 'repeatable', probability_mode: 'weight', status: 'active', prizes, pity_rules: [], bundles: [] })

test('仮置き: サーバーの is_pending を景品に残す（ガチャの中身の「未設定」の目印に使う）', () => {
  const g = setFromServer(set([prize({ is_pending: true }), prize({ id: 2, is_pending: false }), prize({ id: 3 })]) as never, [])
  assert.deepEqual(g.prizes.map((p) => p.is_pending), [true, false, false])
})

test('埋め込みファイル: サーバーの prize.file（stock_quantity・mime_type を含む）を残す', () => {
  const g = setFromServer(set([
    prize({
      id: 1,
      file_id: 10,
      file: { id: 10, original_name: 'art.png', file_size: 2048, stock_quantity: 0, mime_type: 'image/png' },
    }),
    prize({ id: 2, file_id: null, file: null }),
  ]) as never, [])
  assert.deepEqual(g.prizes[0].file, {
    id: 10,
    original_name: 'art.png',
    file_size: 2048,
    stock_quantity: 0,
    mime_type: 'image/png',
  })
  assert.equal(g.prizes[1].file, null)
})
