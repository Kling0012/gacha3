import { test } from 'node:test'
import assert from 'node:assert/strict'
import { fromLocalInput, localInput, ptInput } from '../src/domain/ptEntries.ts'

test('datetime-local と ISO を行き来できる', () => {
  const iso = '2026-11-20T12:34:00.000Z'
  assert.equal(fromLocalInput(localInput(iso)), iso)
  assert.match(localInput(undefined, new Date(2026, 0, 2, 3, 4)), /^2026-01-02T03:04$/)
  assert.equal(fromLocalInput(''), null)
  assert.equal(fromLocalInput('nope'), null)
})

test('pt は 0 以外の整数だけ', () => {
  assert.equal(ptInput(' 300 '), 300)
  assert.equal(ptInput('-50'), -50)
  for (const v of ['0', '', '1.5', 'abc', '-0', '10000001']) assert.equal(ptInput(v), null, v)
})
