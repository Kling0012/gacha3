import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dismiss, pauseAll, resumeAll, toast, toastLoading, toasts, toastState } from '../src/toast.ts'
import { useBusyGuard } from '../src/composables/actState.ts'
import { isPermanentLinkError } from '../src/domain/receive.ts'

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')

function clearToasts() {
  for (const t of [...toasts]) dismiss(t.id)
  toastState.paused = false
  toastState.announce = ''
}

test('toastLoading: 4 秒を超えても消えず、update で文を変えてから自動消去・読み上げされる', (t) => {
  clearToasts()
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] })
  const h = toastLoading('5 件を保存中…')
  assert.equal(toasts.length, 1)
  assert.equal(toasts[0].text, '5 件を保存中…')
  t.mock.timers.tick(50)
  assert.equal(toastState.announce, '5 件を保存中…')

  // 6 秒経っても読み込みトーストは消えない（pause/resume を挟んでもタイマーは付かない）
  t.mock.timers.tick(6000)
  pauseAll()
  resumeAll()
  t.mock.timers.tick(6000)
  assert.equal(toasts.length, 1)
  assert.equal(toasts[0].text, '5 件を保存中…')

  // 完了の update で文を差し替え、4 秒後に消える
  h.update('5 件を保存しました')
  assert.equal(toasts.length, 1)
  assert.equal(toasts[0].text, '5 件を保存しました')
  t.mock.timers.tick(50)
  assert.equal(toastState.announce, '5 件を保存しました')
  t.mock.timers.tick(3949)
  assert.equal(toasts.length, 1)
  t.mock.timers.tick(1)
  assert.equal(toasts.length, 0)
})

test('toastLoading: 途中で手動消去されても update が新しい結果トーストを出す', (t) => {
  clearToasts()
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] })
  const h = toastLoading('保存中…')
  assert.equal(toasts.length, 1)
  dismiss(toasts[0].id)
  assert.equal(toasts.length, 0)

  h.update('保存できませんでした')
  assert.equal(toasts.length, 1)
  assert.equal(toasts[0].text, '保存できませんでした')
  t.mock.timers.tick(50)
  assert.equal(toastState.announce, '保存できませんでした')
  t.mock.timers.tick(4000)
  assert.equal(toasts.length, 0)
})

test('既存の toast(text, action) は従来どおり自動消去される', (t) => {
  clearToasts()
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] })
  toast('保存しました')
  assert.equal(toasts.length, 1)
  t.mock.timers.tick(4000)
  assert.equal(toasts.length, 0)
})

test('useBusyGuard: 実行中の同じキーの再実行を止め、別キーは並行実行でき、失敗時も解除する', async () => {
  const { isBusy, guard } = useBusyGuard()
  let calls = 0
  let release!: () => void
  const p1 = guard('saveAll', async () => {
    calls++
    await new Promise<void>((r) => { release = r })
    return 'ok'
  })
  assert.equal(isBusy('saveAll'), true)
  const p2 = guard('saveAll', async () => { calls++; return 'dup' })
  assert.equal(await p2, undefined)
  assert.equal(calls, 1)

  // 別キーは独立して実行できる
  const other = await guard('addMine', async () => 'other')
  assert.equal(other, 'other')
  assert.equal(isBusy('addMine'), false)

  release()
  assert.equal(await p1, 'ok')
  assert.equal(isBusy('saveAll'), false)

  // 例外が起きても busy が残らない
  await assert.rejects(() => guard('saveAll', async () => { throw new Error('boom') }), /boom/)
  assert.equal(isBusy('saveAll'), false)
})

test('isPermanentLinkError: 404・410・アーカイブのみ恒久エラーとし、5xx や通信失敗は再試行可能にする', () => {
  assert.equal(isPermanentLinkError(404), true)
  assert.equal(isPermanentLinkError(410), true)
  assert.equal(isPermanentLinkError(null, true), true)
  assert.equal(isPermanentLinkError(200, true), true)
  assert.equal(isPermanentLinkError(500), false)
  assert.equal(isPermanentLinkError(503), false)
  assert.equal(isPermanentLinkError(null), false)
})

test('マルチステップの ZIP 保存はすべて toastLoading を使い、Receive.vue の一括保存・追加は連打防止される', () => {
  const rcv = read('views/Receive.vue')
  assert.match(rcv, /toastLoading\(/)
  assert.match(rcv, /guard\('saveAll'/)
  assert.match(rcv, /guard\('addMine'/)
  assert.equal((rcv.match(/:disabled="isBusy\('saveAll'\)"/g) ?? []).length, 2)
  assert.equal((rcv.match(/:busy="isBusy\('addMine'\)"/g) ?? []).length, 2)
  assert.match(rcv, /isPermanentLinkError\(/)
  assert.match(rcv, /v-if="!permanentError"[^>]*@click="load\(\)"/)

  assert.match(read('components/RcvBox.vue'), /:disabled="busy"/)
  assert.match(read('views/account/TargetDetail.vue'), /toastLoading\(/)
  assert.match(read('components/account/DrawLog.vue'), /toastLoading\(/)

  const rcvAll = read('views/ReceiveAll.vue')
  assert.match(rcvAll, /isPermanentLinkError\(/)
  assert.match(rcvAll, /v-if="!permanentError"[^>]*@click="load\(\)"/)
})

test('LoadError.vue は任意の onRetry がある非 401 エラーで再試行ボタンを出し、未指定時は /p リンクのみ', () => {
  const src = read('components/account/LoadError.vue')
  assert.match(src, /onRetry\?: \(\) => void/)
  assert.match(src, /v-else-if="onRetry"/)
  assert.match(src, /@click="onRetry\(\)"/)
  assert.match(src, /v-else class="btn" to="\/p"/)
})

test('FilesTab.vue は失敗時に files を空にせずエラー枠と再試行を出し、各操作に連打防止とシーケンス番号を持つ', () => {
  const src = read('components/account/FilesTab.vue')
  assert.doesNotMatch(src, /catch \(e\) \{\s*files\.value = \[\]/)
  assert.match(src, /let loadSeq = 0/)
  assert.match(src, /if \(my !== loadSeq\) return/)
  assert.match(src, /v-if="loadErr"[\s\S]*@click="load\(\)"/)
  for (const key of ['rename-', 'stock-', 'cost-', 'kind-', 'del-']) {
    assert.ok(src.includes(`guard(\`${key}`), key)
    assert.ok(src.includes(`isBusy(\`${key}`), key)
  }
  assert.ok(src.includes("guard('createText'"))
  assert.ok(src.includes(":disabled=\"isBusy('createText')\""))
})

test('People.vue と Schedule.vue は LoadError の再試行・連打防止・7 日スケルトン・週切替の読み込み状態を持つ', () => {
  const people = read('views/people/People.vue')
  assert.match(people, /<LoadError v-if="loadErr" :error="loadErr" @retry="load" \/>/)
  assert.match(people, /async function load\(\) \{\s*loadErr\.value = null/)
  assert.match(people, /guard\(`restore-\$\{p\.id\}`/)
  assert.match(people, /:disabled="isBusy\(`restore-\$\{p\.id\}`\)"/)

  const sched = read('views/account/Schedule.vue')
  assert.match(sched, /<LoadError v-if="error" :error="error" @retry="load" \/>/)
  assert.match(sched, /v-for="i in 7"/)
  assert.match(sched, /shownMonday/)
  assert.match(sched, /:aria-busy="switching"/)
})
