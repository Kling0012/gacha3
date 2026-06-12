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

test('Admin project name editing stays wired to the project update API', () => {
  const layout = read('src/views/admin/AdminLayout.vue')
  const dashboard = read('src/views/admin/AdminDashboardView.vue')

  assert.match(layout, /const isEditingProjectName = ref\(false\)/, 'Admin layout should expose project-name edit state')
  assert.match(layout, /projectsApi\.update\(projectId\.value, \{ name: trimmedName \}\)/, 'Project name saves must use the project update API')
  assert.match(layout, /project-name-updated/, 'Project name saves should notify child views')
  assert.match(dashboard, /window\.addEventListener\('project-name-updated', handleProjectNameUpdated\)/, 'Dashboard should refresh its subtitle after a rename')
  assert.match(dashboard, /window\.removeEventListener\('project-name-updated', handleProjectNameUpdated\)/, 'Dashboard should remove the rename listener')
})

test('Gacha prize creation can derive the prize name from the selected file', () => {
  const view = read('src/views/admin/AdminGachaView.vue')
  const types = read('src/types/index.ts')

  assert.match(types.match(/export interface GachaPrizeCreate \{[\s\S]*?\n\}/)?.[0] || '', /name\?: string/, 'Prize create payload should not require a separate name')
  assert.match(view, /const canAddPrize = computed/, 'Prize add form should centralize add eligibility')
  assert.match(view, /newPrize\.value\.name\.trim\(\) \|\| newPrize\.value\.file_id/, 'Normal prizes should require either a name or selected file')
  assert.match(view, /name: normalizedName \|\| undefined/, 'Empty prize names should be omitted from the API payload')
  assert.match(view, /:disabled="isAddingPrize \|\| !canAddPrize"/, 'Add button should use the optional-name eligibility rule')
})
