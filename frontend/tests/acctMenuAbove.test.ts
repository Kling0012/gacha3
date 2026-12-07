// #359: アカウントのメニューは上のバーの中にあるので、バーが下の固定の帯（下のタブ・操作の帯）より前でないと項目が隠れる
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')

test('上のバーは下の固定の帯より前に重ねる', () => {
  assert.match(read('style.css'), /\.tabbar \{[^}]*z-index: var\(--z-nav\);/)
  assert.match(read('style.css'), /\n\.topbar \{[^}]*z-index: calc\(var\(--z-nav\) \+ 1\);/)
  assert.match(read('styles/public.css'), /\n\.pub-top \{[^}]*z-index: calc\(var\(--z-nav\) \+ 1\);/)
})
