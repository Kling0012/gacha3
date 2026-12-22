import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { nextTick, ref } from 'vue'
import { useFieldValidation, type FocusContainer, type FocusableNode } from '../src/composables/formValidation.ts'
import { emptyForm, scheduleInput, validateSchedule, validateScheduleFields, type ScheduleForm } from '../src/domain/schedule.ts'

test('useFieldValidation: 複数欄を一度に検査し、入力でその欄だけ消す', () => {
  const v = useFieldValidation<'email' | 'password' | 'agreed'>()

  const ok1 = v.validate({
    email: () => 'メールアドレスを入力してください',
    password: () => 'パスワードを入力してください',
    agreed: () => null,
  })
  assert.equal(ok1, false)
  assert.deepEqual({ ...v.errors }, {
    email: 'メールアドレスを入力してください',
    password: 'パスワードを入力してください',
  })

  v.clear('email')
  assert.equal(v.errors.email, undefined)
  assert.equal(v.errors.password, 'パスワードを入力してください')

  v.clearAll()
  assert.deepEqual({ ...v.errors }, {})

  const ok2 = v.validate({
    email: () => null,
    password: () => undefined,
  })
  assert.equal(ok2, true)
  assert.deepEqual({ ...v.errors }, {})
})

test('useFieldValidation: 失敗時に DOM 順で最初の無効な入力へフォーカスを移す', async () => {
  const focused: string[] = []
  const inputNode: FocusableNode = {
    focus: () => focused.push('email'),
    matches: () => true,
  }
  const container: FocusContainer = {
    querySelector: (sel) => (sel === '[aria-invalid="true"]' ? inputNode : null),
  }
  const formRef = ref<FocusContainer | null>(container)
  const v = useFieldValidation<'email' | 'password'>(formRef)

  assert.equal(v.validate({ email: () => '必須', password: () => '必須' }), false)
  assert.deepEqual(focused, [])
  await nextTick()
  assert.deepEqual(focused, ['email'])
})

test('useFieldValidation: グループ要素が aria-invalid="true" のときは中の最初の操作要素へフォーカスする', async () => {
  const focused: string[] = []
  const firstCheckbox: FocusableNode = {
    focus: () => focused.push('weekday-0'),
    matches: () => true,
  }
  const fieldsetNode: FocusableNode = {
    focus: () => focused.push('fieldset'),
    matches: () => false,
    querySelector: () => firstCheckbox,
  }
  const container: FocusContainer = {
    querySelector: (sel) => (sel === '[aria-invalid="true"]' ? fieldsetNode : null),
  }
  const v = useFieldValidation<'weekdays'>(ref(container))

  assert.equal(v.applyErrors({ weekdays: '曜日を選んでください' }), false)
  await nextTick()
  assert.deepEqual(focused, ['weekday-0'])
})

test('useFieldValidation: 通ったときはフォーカスを動かさず、setError で個別に設定・解除できる', async () => {
  let called = 0
  const container: FocusContainer = {
    querySelector: () => ({ focus: () => { called++ }, matches: () => true }),
  }
  const v = useFieldValidation<'agreed'>(ref(container))

  assert.equal(v.validate({ agreed: () => null }), true)
  await nextTick()
  assert.equal(called, 0)

  v.setError('agreed', '同意してください')
  assert.equal(v.errors.agreed, '同意してください')
  v.setError('agreed', '')
  assert.equal(v.errors.agreed, undefined)
})

const scheduleForm = (over: Partial<ScheduleForm> = {}): ScheduleForm => ({
  ...emptyForm('2026-12-08'),
  title: '雑談',
  ...over,
})

test('validateScheduleFields: 正常な 1 回だけ・毎週の予定は空のマップを返す', () => {
  assert.deepEqual(validateScheduleFields(scheduleInput(scheduleForm())), {})
  assert.deepEqual(validateScheduleFields(scheduleInput(scheduleForm({ kind: 'weekly', ends_on: '2026-12-15' }))), {})
})

test('validateScheduleFields: 7 つの欄それぞれに誤りを割り当て、複数の誤りを同時に返す', () => {
  assert.deepEqual(
    validateScheduleFields(scheduleInput(scheduleForm({ title: '  ', date: '', start_time: '', end_time: '' }))),
    {
      title: '題名を入力してください',
      date: '日付を選んでください',
      start_time: '開始時刻を入力してください',
      end_time: '終了時刻を入力してください',
    },
  )

  assert.deepEqual(
    validateScheduleFields(scheduleInput(scheduleForm({ title: 'あ'.repeat(101) }))),
    { title: '題名は 100 文字以内にしてください' },
  )

  assert.deepEqual(
    validateScheduleFields(scheduleInput(scheduleForm({ kind: 'weekly', title: '', weekdays: [], starts_on: '' }))),
    {
      title: '題名を入力してください',
      weekdays: '曜日を選んでください',
      starts_on: '開始日を選んでください',
    },
  )

  assert.deepEqual(
    validateScheduleFields(scheduleInput(scheduleForm({ kind: 'weekly', starts_on: '2026-12-08', ends_on: '2026-12-07' }))),
    { ends_on: '終了日は開始日以降にしてください' },
  )

  assert.deepEqual(
    validateScheduleFields(scheduleInput(scheduleForm({ kind: 'weekly', weekdays: [0], starts_on: '2026-12-08', ends_on: '2026-12-12' }))),
    { ends_on: '終了日までに選んだ曜日がありません' },
  )

  // validateSchedule の後方互換を保つ
  assert.equal(validateSchedule(scheduleInput(scheduleForm({ start_time: '' }))), '開始時刻と終了時刻を入力してください')
  assert.equal(validateSchedule(scheduleInput(scheduleForm({ end_time: '' }))), '開始時刻と終了時刻を入力してください')
})

test('7 つの novalidate フォームすべてが useFieldValidation と FormField を使う', () => {
  const files = [
    '../src/views/Auth.vue',
    '../src/views/auth/Reset.vue',
    '../src/views/auth/Invite.vue',
    '../src/views/auth/SignupEmail.vue',
    '../src/components/account/ScheduleSheet.vue',
    '../src/components/account/CreateSheet.vue',
    '../src/components/account/FilesTab.vue',
  ]
  for (const rel of files) {
    const src = readFileSync(new URL(rel, import.meta.url), 'utf8')
    assert.match(src, /useFieldValidation/, `${rel} uses useFieldValidation`)
    assert.match(src, /<FormField\b/, `${rel} uses FormField`)
  }
  const terms = readFileSync(new URL('../src/components/TermsBox.vue', import.meta.url), 'utf8')
  assert.match(terms, /:aria-describedby="error \? resolvedErrorId : undefined"/)
})
