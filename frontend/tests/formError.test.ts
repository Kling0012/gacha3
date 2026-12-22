import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createSSRApp, defineComponent, h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { useFormError } from '../src/composables/formError.ts'

test('useFormError: generates unique IDs per instance via Vue 3.5 useId()', async () => {
  const ids: string[] = []
  const Comp = defineComponent({
    setup() {
      const a = useFormError()
      const b = useFormError()
      ids.push(a.errorId, b.errorId)
      return () => h('div', [a.errorId, b.errorId])
    },
  })
  await renderToString(createSSRApp(Comp))
  assert.equal(ids.length, 2)
  assert.ok(ids[0].length > 0)
  assert.ok(ids[1].length > 0)
  assert.notEqual(ids[0], ids[1])
})

test('useFormError: preserves hint IDs before error, merges alert ID during error, and restores on clear', () => {
  const err = useFormError('err-1')

  // Valid state: preserves hint ID, omits aria-invalid
  assert.deepEqual(err.fieldAttrs('password', 'pw-rule'), {
    'aria-invalid': undefined,
    'aria-describedby': 'pw-rule',
  })
  assert.deepEqual(err.fieldAttrs('email'), {
    'aria-invalid': undefined,
    'aria-describedby': undefined,
  })

  // Generic server error (no targetFields): marks all fields invalid
  err.set('メールアドレスまたはパスワードが違います')
  assert.equal(err.message.value, 'メールアドレスまたはパスワードが違います')
  assert.deepEqual(err.fieldAttrs('email'), {
    'aria-invalid': 'true',
    'aria-describedby': 'err-1',
  })
  assert.deepEqual(err.fieldAttrs('password', 'pw-rule'), {
    'aria-invalid': 'true',
    'aria-describedby': 'pw-rule err-1',
  })

  // Clear resets invalid state while retaining hint IDs
  err.clear()
  assert.equal(err.message.value, '')
  assert.deepEqual(err.fieldAttrs('email'), {
    'aria-invalid': undefined,
    'aria-describedby': undefined,
  })
  assert.deepEqual(err.fieldAttrs('password', 'pw-rule'), {
    'aria-invalid': undefined,
    'aria-describedby': 'pw-rule',
  })
})

test('useFormError: targets specific failing fields without marking valid sibling fields', () => {
  const err = useFormError('err-2')

  err.set('認証コードは 6 桁の数字です', ['code'])
  assert.equal(err.isInvalid('code'), true)
  assert.equal(err.isInvalid('email'), false)
  assert.equal(err.isInvalid('password'), false)

  assert.deepEqual(err.fieldAttrs('code', 'code-hint'), {
    'aria-invalid': 'true',
    'aria-describedby': 'code-hint err-2',
  })
  assert.deepEqual(err.fieldAttrs('password', 'pw-rule'), {
    'aria-invalid': undefined,
    'aria-describedby': 'pw-rule',
  })
  assert.deepEqual(err.fieldAttrs('email'), {
    'aria-invalid': undefined,
    'aria-describedby': undefined,
  })
})

test('useFormError: supports alert-only errors with empty targetFields and deduplicates hint IDs', () => {
  const err = useFormError('err-3')

  // Alert-only error (e.g. OAuth or upload error)
  err.set('パスキーでログインできませんでした', [])
  assert.equal(err.message.value, 'パスキーでログインできませんでした')
  assert.equal(err.isInvalid(), false)
  assert.equal(err.isInvalid('email'), false)
  assert.equal(err.describedBy('email'), undefined)

  // Setting empty message clears invalid state
  err.set('エラー', ['sel'])
  assert.equal(err.describedBy('sel', ['hint-a', false, null, undefined, 'hint-a']), 'hint-a err-3')
  err.set('')
  assert.equal(err.isInvalid('sel'), false)
  assert.equal(err.describedBy('sel', ['hint-a', undefined]), 'hint-a')
})
