// 回す画面の 503（#222）: Retry-After だけ待って、1 回だけ自動で押し直す。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { BUSY_TEXT, DEFAULT_WAIT_SEC, retryAfterOf, retrySeconds, withBusyRetry } from '../src/domain/rollRetry.ts'

// ApiError と同じ形（status を持つ Error）
const fail = (status: number, retryAfter?: number) => Object.assign(new Error(status === 503 ? '混み合っています。少し待ってからもう一度お試しください' : `失敗 ${status}`), retryAfter == null ? { status } : { status, retryAfter })

function plan() {
  const calls: string[] = []
  return { calls, wait: async (sec: number) => { calls.push(`wait ${sec}`) } }
}

test('503 なら Retry-After の秒数だけ待って、1 回だけ送り直す', async () => {
  const { calls, wait } = plan()
  let n = 0
  const send = async () => { calls.push('send'); return ++n === 1 ? Promise.reject(fail(503, 7)) : Promise.resolve('ok') }
  assert.equal(await withBusyRetry(send, { wait }), 'ok')
  assert.deepEqual(calls, ['send', 'wait 7', 'send'])
})

test('Retry-After が無ければ 5 秒', async () => {
  const { calls, wait } = plan()
  let n = 0
  const send = async () => { calls.push('send'); return ++n === 1 ? Promise.reject(fail(503)) : 0 }
  await withBusyRetry(send, { wait })
  assert.deepEqual(calls, ['send', 'wait 5', 'send'])
  assert.equal(DEFAULT_WAIT_SEC, 5)
})

test('押し直しも 503 なら、そのエラーをそのまま出す。3 回は送らない', async () => {
  const { calls, wait } = plan()
  const send = async () => { calls.push('send'); throw fail(503) }
  await assert.rejects(withBusyRetry(send, { wait }), /混み合っています/)
  assert.deepEqual(calls, ['send', 'wait 5', 'send'])
})

test('503 以外のエラーのときは待たずに押し直さない', async () => {
  for (const e of [fail(500), fail(400), fail(409), fail(429), fail(0), fail(502, 3), new TypeError('boom')]) {
    const { calls, wait } = plan()
    const send = async () => { calls.push('send'); throw e }
    await assert.rejects(withBusyRetry(send, { wait }))
    assert.deepEqual(calls, ['send'], String(e))
  }
})

test('200 が返ったら押し直さない。同じ引きを 2 回送らない', async () => {
  const { calls, wait } = plan()
  const send = async () => { calls.push('send'); return 'ok' }
  assert.equal(await withBusyRetry(send, { wait }), 'ok')
  assert.deepEqual(calls, ['send'])
})

test('待っている間だけ「混んでいるので待っています」を出す', async () => {
  assert.equal(BUSY_TEXT, '混んでいるので待っています')
  for (const first of ['busy-ok', 'busy-busy', 'ok', 'fail']) {
    const on: boolean[] = []
    const send = async () => {
      if (first === 'busy-ok' && on.length === 0) throw fail(503)
      if (first === 'busy-busy') throw fail(503)
      if (first === 'fail') throw fail(500)
      return 0
    }
    await withBusyRetry(send, { wait: async () => {}, waiting: (v) => on.push(v) }).catch(() => undefined)
    assert.deepEqual(on, first.startsWith('busy') ? [true, false] : [], first)
  }
})

test('Retry-After の読み方: 秒数だけ。読めなければ null', () => {
  assert.equal(retryAfterOf('5'), 5)
  assert.equal(retryAfterOf('0'), 0)
  assert.equal(retryAfterOf(' 12 '), 12)
  for (const h of [null, '', 'abc', '-1', '2.5', 'Wed, 21 Oct 2015 07:28:00 GMT']) assert.equal(retryAfterOf(h), null, String(h))
})

test('待つ秒数: 503 だけ。ほかの失敗は押し直さない', () => {
  assert.equal(retrySeconds(fail(503, 12)), 12)
  assert.equal(retrySeconds(fail(503)), 5)
  assert.equal(retrySeconds(fail(500, 3)), null)
  assert.equal(retrySeconds(fail(0)), null)
  assert.equal(retrySeconds(null), null)
  assert.equal(retrySeconds('混み合っています'), null)
})
