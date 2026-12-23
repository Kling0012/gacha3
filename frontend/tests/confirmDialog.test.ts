import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { confirmState, resolveConfirm, useConfirm } from '../src/composables/confirm.ts'

const SRC = fileURLToPath(new URL('../src/', import.meta.url))
const allFiles = (d: string): string[] =>
  readdirSync(d).flatMap((n) => {
    const p = join(d, n)
    return statSync(p).isDirectory() ? allFiles(p) : /\.(vue|ts)$/.test(n) ? [p] : []
  })
const rel = (f: string) => f.slice(SRC.length).split(sep).join('/')

test('useConfirm: 承諾すると true で解決し状態を閉じる', async () => {
  const { confirm } = useConfirm()
  const p = confirm({
    title: '「デジタルガチャ」を削除しますか？',
    message: '引いた記録もすべて削除されます。この操作は取り消せません。',
    confirmLabel: '削除する',
    tone: 'danger',
  })
  assert.ok(confirmState.current)
  assert.equal(confirmState.current.title, '「デジタルガチャ」を削除しますか？')
  assert.equal(confirmState.current.message, '引いた記録もすべて削除されます。この操作は取り消せません。')
  assert.equal(confirmState.current.confirmLabel, '削除する')
  assert.equal(confirmState.current.cancelLabel, 'キャンセル')
  assert.equal(confirmState.current.tone, 'danger')

  resolveConfirm(true)
  assert.equal(await p, true)
  assert.equal(confirmState.current, null)
})

test('useConfirm: キャンセルすると false で解決し、既定値が補われる', async () => {
  const { confirm } = useConfirm()
  const p = confirm({
    title: '送信しますか？',
    confirmLabel: '送る',
  })
  assert.ok(confirmState.current)
  assert.equal(confirmState.current.message, '')
  assert.equal(confirmState.current.cancelLabel, 'キャンセル')
  assert.equal(confirmState.current.tone, 'primary')

  resolveConfirm(false)
  assert.equal(await p, false)
  assert.equal(confirmState.current, null)
})

test('useConfirm: 連打や多重呼び出しは即座に false で解決し、Promise を宙吊りにしない', async () => {
  const { confirm } = useConfirm()
  const first = confirm({
    title: '最初の確認',
    confirmLabel: '削除する',
    tone: 'danger',
  })
  const second = confirm({
    title: '二重呼び出し',
    confirmLabel: '削除する',
    tone: 'danger',
  })
  assert.equal(await second, false)
  assert.equal(confirmState.current?.title, '最初の確認')

  resolveConfirm(true)
  assert.equal(await first, true)
  assert.equal(confirmState.current, null)
})

test('frontend/src/ に window.confirm や素のブラウザ confirm() が残っていない', () => {
  const bad: string[] = []
  for (const f of allFiles(SRC)) {
    const r = rel(f)
    if (r === 'composables/confirm.ts') continue
    const code = readFileSync(f, 'utf8')
    if (/\bwindow\.confirm\s*\(/.test(code)) bad.push(`${r}: window.confirm`)
    // useConfirm をインポートしていないファイルでの confirm( 呼び出しを禁止
    if (/(?<!use)\bconfirm\s*\(/.test(code) && !code.includes('useConfirm')) {
      bad.push(`${r}: bare confirm()`)
    }
    // 文字列を直接渡す旧 confirm('...') 形式も禁止
    if (/(?<!use)\bconfirm\s*\(\s*['"`]/.test(code)) {
      bad.push(`${r}: string confirm()`)
    }
  }
  assert.deepEqual(bad, [])
})

test('ConfirmDialog は App.vue にマウントされ、要件の属性・トークン・モーション配慮を満たす', () => {
  const app = readFileSync(new URL('../src/App.vue', import.meta.url), 'utf8')
  assert.match(app, /<ConfirmDialog\s*\/>/)

  const dlg = readFileSync(new URL('../src/components/ConfirmDialog.vue', import.meta.url), 'utf8')
  assert.match(dlg, /aria-labelledby="confirm-dialog-title"/)
  assert.match(dlg, /:aria-describedby=/)
  assert.match(dlg, /alertdialog/)
  assert.match(dlg, /useSheet\(dlg\)/)
  assert.match(dlg, /route\.fullPath/)
  assert.match(dlg, /prefers-reduced-motion: reduce/)
  assert.match(dlg, /min-height: var\(--tap\)/)
  assert.doesNotMatch(dlg, /#[0-9a-fA-F]{3,8}\b/)

  // Plan.vue は専用の申し込み確認ダイアログを維持する
  const plan = readFileSync(new URL('../src/views/account/Plan.vue', import.meta.url), 'utf8')
  assert.match(plan, /class="ac-confirm"/)
})
