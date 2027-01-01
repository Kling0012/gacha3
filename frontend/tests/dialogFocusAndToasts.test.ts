import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (rel: string) => readFileSync(new URL(rel, import.meta.url), 'utf8')
const planSrc = read('../src/views/account/Plan.vue')
const securitySrc = read('../src/views/account/Security.vue')
const toasterSrc = read('../src/components/Toaster.vue')
const styleCss = read('../src/style.css')

test('Plan.vue awaits nextTick() before calling showModal()', () => {
  assert.match(planSrc, /import\s*\{[^}]*\bnextTick\b[^}]*\}\s*from\s*'vue'/)
  const askMatch = planSrc.match(/async\s+function\s+ask\s*\([^)]*\)\s*\{[\s\S]*?\n\}/)
  assert.ok(askMatch, 'ask() should be async')
  const askBody = askMatch[0]
  const setIdx = askBody.indexOf('confirmTier.value =')
  const tickIdx = askBody.indexOf('await nextTick()')
  const modalIdx = askBody.indexOf('showModal()')
  assert.ok(setIdx >= 0 && tickIdx > setIdx && modalIdx > tickIdx, 'confirmTier is set, then nextTick() is awaited, then showModal() is called')
})

test('Security.vue uses a native modal <dialog role="alertdialog"> with nextTick and showModal/close', () => {
  assert.match(securitySrc, /import\s*\{[^}]*\bnextTick\b[^}]*\}\s*from\s*'vue'/)
  assert.doesNotMatch(securitySrc, /<div[^>]*role="alertdialog"/)
  assert.match(
    securitySrc,
    /<dialog[^>]*ref="disableDlg"[^>]*class="ac-confirm"[^>]*role="alertdialog"[^>]*aria-labelledby="ask-h"[^>]*@close="askDisable = false"/,
  )
  const addMatch = securitySrc.match(/async\s+function\s+add\s*\([^)]*\)\s*\{[\s\S]*?\n\}/)
  assert.ok(addMatch, 'add() exists')
  const addBody = addMatch[0]
  const tickIdx = addBody.indexOf('await nextTick()')
  const modalIdx = addBody.indexOf('disableDlg.value?.showModal()')
  assert.ok(tickIdx >= 0 && modalIdx > tickIdx, 'add() awaits nextTick() before disableDlg.value?.showModal()')
  assert.match(securitySrc, /disableDlg\.value\?\.close\(\)/)
  assert.match(securitySrc, /@click="disableDlg\?\.close\(\)"/)
})

test('Toaster.vue uses popover="manual", exposes message text, and links action button with aria-describedby', () => {
  const tpl = toasterSrc.slice(toasterSrc.indexOf('<template>'), toasterSrc.indexOf('</template>'))
  const popoverOpenIdx = tpl.indexOf('popover="manual"')
  const liveRegionIdx = tpl.indexOf('role="status"')
  const txIdx = tpl.indexOf('class="tx"')
  assert.ok(popoverOpenIdx >= 0, 'Toaster container sets popover="manual"')
  assert.ok(liveRegionIdx > popoverOpenIdx, 'role="status" live region is inside the popover container')
  assert.ok(txIdx > popoverOpenIdx, 'toast items are inside the popover container')

  const txTag = tpl.match(/<span[^>]*class="tx"[^>]*>/)?.[0] ?? ''
  assert.ok(txTag, '<span class="tx"> exists')
  assert.doesNotMatch(txTag, /aria-hidden="true"/, '.tx must not hide text with aria-hidden="true"')
  assert.match(txTag, /:id="`toast-tx-\$\{t\.id\}`"/)

  const btnTag = tpl.match(/<button[^>]*class="toast-btn"[^>]*>/)?.[0] ?? ''
  assert.ok(btnTag, '<button class="toast-btn"> exists')
  assert.match(btnTag, /:aria-describedby="`toast-tx-\$\{t\.id\}`"/)

  assert.match(toasterSrc, /typeof el\.showPopover !== 'function'/)
  assert.match(toasterSrc, /typeof el\.hidePopover !== 'function'/)
  assert.match(toasterSrc, /el\.hidePopover\(\)/)
  assert.match(toasterSrc, /el\.showPopover\(\)/)
})

test('style.css resets default [popover] styles on .toaster[popover] while preserving pointer-events', () => {
  assert.match(styleCss, /\.toaster \{[^}]*pointer-events: none;/)
  assert.match(styleCss, /\.toaster\[popover\] \{[^}]*margin: 0;[^}]*padding: 0;[^}]*border: 0;[^}]*background: transparent;[^}]*overflow: visible;/)
  assert.match(styleCss, /\.toast \{[^}]*pointer-events: auto;/)
})
