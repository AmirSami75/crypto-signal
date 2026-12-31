// Run: npm test — node strips the types from the module it imports.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { parseDrawings } from '../src/lib/chartStorage.ts'

const line = { name: 'segment', points: [{ timestamp: 1, value: 2 }, { timestamp: 3, value: 4 }] }

test('keeps the lines it can draw and drops everything else', () => {
  const damaged = [
    null,
    { name: 'gone', points: line.points },
    { name: 'segment' },
    { name: 'segment', points: [] },
    { name: 'segment', points: [null] },
    { name: 'segment', points: [{ timestamp: 1, value: 'x' }] },
  ]
  assert.deepEqual(parseDrawings([line, ...damaged], ['segment']), [line])
})

test('anything but a list is no drawings', () => {
  for (const raw of [null, {}, 'x', 1]) assert.deepEqual(parseDrawings(raw, ['segment']), [])
})
