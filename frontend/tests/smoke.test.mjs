import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'
import test from 'node:test'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(resolve(root, path), 'utf8')

test('Modal keeps the v-model:show close contract', () => {
  const source = read('src/components/common/Modal.vue')

  assert.match(source, /update:show/, 'Modal must emit update:show for v-model users')
  assert.match(source, /emit\('update:show', false\)/, 'Modal close paths must clear the show model')
  assert.match(source, /emit\('close'\)/, 'Modal must preserve the close event')
  assert.match(source, /function close\(\)/, 'Modal close behavior must be centralized')
})

test('ConfirmDialog supports both explicit cancel and v-model:show users', () => {
  const source = read('src/components/common/ConfirmDialog.vue')

  assert.match(source, /update:show/, 'ConfirmDialog must expose update:show when used with v-model:show')
  assert.match(source, /emit\('update:show', false\)/, 'Canceling must clear the show model')
  assert.match(source, /emit\('cancel'\)/, 'Canceling must still notify existing @cancel handlers')
})

test('Pagination preserves file-list paging API and item range math', () => {
  const source = read('src/components/common/Pagination.vue')
  const adminFiles = read('src/views/admin/AdminFilesView.vue')

  assert.match(source, /page-change/, 'Pagination must keep the page-change event used by AdminFilesView')
  assert.match(source, /update:page/, 'Pagination must also support v-model-style page updates')
  assert.match(source, /pageSize\?: number/, 'Pagination must accept pageSize')
  assert.match(source, /currentPage - 1\) \* props\.pageSize \+ 1/, 'Range start must use pageSize')
  assert.match(source, /currentPage \* props\.pageSize/, 'Range end must use pageSize')
  assert.match(adminFiles, /@page-change="goToPage"/, 'AdminFilesView should continue receiving page-change')
})

test('Badge preserves compact and dot variants used across admin views', () => {
  const source = read('src/components/common/Badge.vue')
  const adminFiles = read('src/views/admin/AdminFilesView.vue')

  assert.match(source, /size\?: 'sm' \| 'md'/, 'Badge must support size="sm"')
  assert.match(source, /dot\?: boolean/, 'Badge must support dot')
  assert.match(source, /v-if="dot"/, 'Badge must render the dot marker')
  assert.match(adminFiles, /<Badge[^>]+dot/, 'Smoke fixture should cover a dot consumer')
})

test('StatCard renders trend slot content used by file summary cards', () => {
  const source = read('src/components/common/StatCard.vue')
  const adminFiles = read('src/views/admin/AdminFilesView.vue')

  assert.match(source, /\$slots\.trend/, 'StatCard must detect the trend slot')
  assert.match(source, /<slot name="trend"/, 'StatCard must render trend slot content')
  assert.match(adminFiles, /<template #trend>/, 'Smoke fixture should cover a trend-slot consumer')
})
