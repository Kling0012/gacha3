// 読み込み中スケルトン・永続ライブリージョン・ファイル選択ラベルのアクセシビリティ回帰テスト
// WCAG 2.2 SC 4.1.2 Name, Role, Value / SC 4.1.3 Status Messages
import { fileURLToPath } from 'node:url'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, sep } from 'node:path'

const SRC = fileURLToPath(new URL('../src/', import.meta.url))

function vueFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n)
    return statSync(p).isDirectory() ? vueFiles(p) : n.endsWith('.vue') ? [p] : []
  })
}

function templateOf(file: string): string {
  const s = readFileSync(file, 'utf8')
  return (s.match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '').replace(/<!--[\s\S]*?-->/g, '')
}

function openingTags(tpl: string): string[] {
  return tpl.match(/<[a-zA-Z][\w-]*\b(?:"[^"]*"|'[^']*'|[^>"'])*>/g) ?? []
}

test('汎用要素 (div / span / p) に role なしで aria-label を付けない', () => {
  const bad: string[] = []
  for (const f of vueFiles(SRC)) {
    const rel = f.slice(SRC.length).split(sep).join('/')
    for (const tag of openingTags(templateOf(f))) {
      const name = tag.match(/^<([a-zA-Z][\w-]*)/)?.[1]
      if ((name === 'div' || name === 'span' || name === 'p') && /\s:?aria-label=/.test(tag) && !/\s:?role=/.test(tag)) {
        bad.push(`${rel}: ${tag.replace(/\s+/g, ' ')}`)
      }
    }
  }
  assert.deepEqual(bad, [])
})

test('label 要素に禁止された aria-disabled を付けない', () => {
  const bad: string[] = []
  for (const f of vueFiles(SRC)) {
    const rel = f.slice(SRC.length).split(sep).join('/')
    for (const tag of openingTags(templateOf(f))) {
      if (/^<label\b/.test(tag) && /\s:?aria-disabled=/.test(tag)) {
        bad.push(`${rel}: ${tag.replace(/\s+/g, ' ')}`)
      }
    }
  }
  assert.deepEqual(bad, [])
})

test('role="status"・aria-live・LiveStatus 要素に直接 v-if を付けない', () => {
  const bad: string[] = []
  for (const f of vueFiles(SRC)) {
    const rel = f.slice(SRC.length).split(sep).join('/')
    for (const tag of openingTags(templateOf(f))) {
      const isLive = /^<LiveStatus\b/.test(tag) || /\brole="status"/.test(tag) || /\s:?aria-live=/.test(tag)
      if (isLive && /\sv-if=/.test(tag)) {
        bad.push(`${rel}: ${tag.replace(/\s+/g, ' ')}`)
      }
    }
  }
  assert.deepEqual(bad, [])
})

test('LoadingState.vue は aria-busy="true" と .sr-only の読み込み中テキストを持つ', () => {
  const s = readFileSync(join(SRC, 'components/LoadingState.vue'), 'utf8')
  assert.match(s, /label:\s*'読み込み中'/)
  assert.match(s, /aria-busy="true"/)
  assert.match(s, /class="sr-only"/)
})

test('LiveStatus.vue は永続ライブリージョンを提供し、空時は display: none を使わず畳む', () => {
  const s = readFileSync(join(SRC, 'components/LiveStatus.vue'), 'utf8')
  const style = s.match(/<style[^>]*>([\s\S]*)<\/style>/)?.[1] ?? ''
  assert.match(s, /:role="mode === 'status' \? 'status' : undefined"/)
  assert.match(s, /:aria-live="mode === 'polite' \? 'polite' : undefined"/)
  assert.match(s, /aria-atomic="true"/)
  assert.match(style, /\.live-status:empty\s*\{/)
  assert.doesNotMatch(style, /display:\s*none/)
})

test('style.css は無効なファイル選択ラベルを .btn.file:has(input:disabled) で装飾する', () => {
  const css = readFileSync(join(SRC, 'style.css'), 'utf8')
  assert.match(css, /\.btn\[disabled\][^\{]*\.btn\.file:has\(input:disabled\)\s*\{\s*opacity:\s*\.45;\s*cursor:\s*not-allowed;\s*\}/)
})

test('ListenerPicker.vue は検索件数と該当なしメッセージを永続 LiveStatus で通知する', () => {
  const s = readFileSync(join(SRC, 'components/ListenerPicker.vue'), 'utf8')
  assert.match(s, /import LiveStatus from '\.\/LiveStatus\.vue'/)
  assert.match(s, /<LiveStatus\b[^>]*>/)
  assert.match(s, /人が見つかりました/)
  assert.match(s, /に当てはまる参加者はいません。/)
})
