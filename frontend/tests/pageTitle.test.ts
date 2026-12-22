import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { computed, effectScope, nextTick, ref } from 'vue'
import {
  PROJECT_SECTION_TITLES,
  SITE_TITLE,
  formatPageTitle,
  projectSectionTitle,
  resolveRouteTitle,
  usePageTitle,
} from '../src/composables/pageTitle.ts'

const readSrc = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')

function withMockDocument(initialTitle: string, run: (doc: { title: string }) => Promise<void> | void) {
  const prev = Object.getOwnPropertyDescriptor(globalThis, 'document')
  const doc = { title: initialTitle }
  Object.defineProperty(globalThis, 'document', { value: doc, configurable: true, writable: true })
  const restore = () => {
    if (prev) Object.defineProperty(globalThis, 'document', prev)
    else delete (globalThis as { document?: unknown }).document
  }
  try {
    const res = run(doc)
    if (res && typeof (res as Promise<void>).finally === 'function') {
      return (res as Promise<void>).finally(restore)
    }
    restore()
    return res
  } catch (e) {
    restore()
    throw e
  }
}

test('formatPageTitle formats titles consistently with SITE_TITLE', () => {
  assert.equal(formatPageTitle('ガチャ'), `ガチャ – ${SITE_TITLE}`)
  assert.equal(formatPageTitle('ガチャ – 夏祭り'), `ガチャ – 夏祭り – ${SITE_TITLE}`)
  assert.equal(formatPageTitle(SITE_TITLE), SITE_TITLE)
  assert.equal(formatPageTitle(''), SITE_TITLE)
  assert.equal(formatPageTitle('   '), SITE_TITLE)
  assert.equal(formatPageTitle(null), SITE_TITLE)
  assert.equal(formatPageTitle(undefined), SITE_TITLE)
})

test('resolveRouteTitle handles static strings, resolver functions, and missing meta', () => {
  assert.equal(resolveRouteTitle({ meta: { title: 'アカウント設定' }, params: {} }), 'アカウント設定')
  assert.equal(resolveRouteTitle({ meta: {}, params: {} }), undefined)

  const expected: Record<string, string> = {
    sets: 'ガチャ',
    run: 'ガチャ実行',
    targets: '参加者',
    history: '履歴',
    settings: 'イベントの設定',
  }
  const seen = new Set<string>()
  for (const [section, label] of Object.entries(expected)) {
    const resolved = resolveRouteTitle({ meta: { title: projectSectionTitle }, params: { pid: '10', section } })
    assert.equal(resolved, label)
    assert.equal(formatPageTitle(resolved), `${label} – ${SITE_TITLE}`)
    seen.add(resolved!)
  }
  assert.equal(seen.size, Object.keys(PROJECT_SECTION_TITLES).length)
  assert.equal(resolveRouteTitle({ meta: { title: projectSectionTitle }, params: { pid: '10', section: 'unknown' } }), 'イベント')
})

test('usePageTitle reacts to reactive updates and stops updating after scope disposal', async () => {
  await withMockDocument('初期タイトル', async (doc) => {
    const section = ref('ガチャ')
    const projectName = ref<string | null>(null)
    const scope = effectScope()

    scope.run(() => {
      usePageTitle(computed(() => (projectName.value ? `${section.value} – ${projectName.value}` : section.value)))
    })

    assert.equal(doc.title, `ガチャ – ${SITE_TITLE}`)

    projectName.value = '夏祭り'
    await nextTick()
    assert.equal(doc.title, `ガチャ – 夏祭り – ${SITE_TITLE}`)

    section.value = '履歴'
    await nextTick()
    assert.equal(doc.title, `履歴 – 夏祭り – ${SITE_TITLE}`)

    // Simulate navigating away: router sets new route title and previous view unmounts
    scope.stop()
    doc.title = `メンバー – ${SITE_TITLE}`

    // Late async update from previous view must not overwrite current route title
    projectName.value = '古いイベント'
    await nextTick()
    assert.equal(doc.title, `メンバー – ${SITE_TITLE}`)
  })
})

test('usePageTitle preserves existing document.title when source is null or blank', async () => {
  await withMockDocument(`メンバー詳細 – ${SITE_TITLE}`, async (doc) => {
    const title = ref<string | null>(null)
    const scope = effectScope()
    scope.run(() => {
      usePageTitle(title)
    })

    assert.equal(doc.title, `メンバー詳細 – ${SITE_TITLE}`)

    title.value = '花子 さん'
    await nextTick()
    assert.equal(doc.title, `花子 さん – ${SITE_TITLE}`)

    title.value = '   '
    await nextTick()
    assert.equal(doc.title, `花子 さん – ${SITE_TITLE}`)

    scope.stop()
  })
})

test('router.ts defines distinct titles across event, settings, member, and Discord routes', () => {
  const routerSrc = readSrc('router.ts')
  assert.match(routerSrc, /title:\s*projectSectionTitle,\s*project:\s*true/)
  assert.match(routerSrc, /document\.title\s*=\s*formatPageTitle\(resolveRouteTitle\(to\)\)/)

  const expectedStaticTitles: Record<string, string> = {
    '/p': 'イベント',
    '/settings/account': 'アカウント設定',
    '/settings/login': 'ログインと安全',
    '/settings/profile': 'プロフィール設定',
    '/listeners': 'メンバー',
    '/listeners/:lid': 'メンバー詳細',
    '/discord': 'Discord 連携',
    '/discord/callback': 'Discord 連携の確認',
    '/admin/discord': 'Discord の管理',
  }

  const titles = new Set<string>()
  for (const [path, title] of Object.entries(expectedStaticTitles)) {
    const escapedPath = path.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    const re = new RegExp(`path: '${escapedPath}'[^\\n]*title: '${title}'`)
    assert.match(routerSrc, re, `${path} should have meta.title '${title}'`)
    titles.add(title)
  }
  assert.equal(titles.size, Object.keys(expectedStaticTitles).length)
})

test('detail views bind usePageTitle and guard stale async responses', () => {
  const section = readSrc('views/project/ProjectSection.vue')
  assert.match(section, /usePageTitle\(/)
  assert.match(section, /const my = \+\+seq/)
  assert.match(section, /if \(my !== seq\) return/)
  assert.match(section, /onBeforeUnmount\(\(\) => \{ seq\+\+ \}\)/)

  const dashboard = readSrc('views/project/Dashboard.vue')
  assert.match(dashboard, /usePageTitle\(/)
  assert.match(dashboard, /onBeforeUnmount\(\(\) => \{ seq\+\+ \}\)/)

  const person = readSrc('views/people/PersonDetail.vue')
  assert.match(person, /usePageTitle\(/)
  assert.match(person, /const my = \+\+seq/)
  assert.match(person, /if \(my !== seq\) return/)
  assert.match(person, /onBeforeUnmount\(\(\) => \{ seq\+\+ \}\)/)

  const pub = readSrc('views/PublicProject.vue')
  assert.match(pub, /usePageTitle\(/)
  assert.doesNotMatch(pub, /document\.title\s*=/)
  assert.match(pub, /onBeforeUnmount\(\(\) => \{ pageSeq\+\+; histSeq\+\+ \}\)/)
})
