import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import {
  availableCount,
  lastClipIsShort,
  manualClipError,
  maxCount,
  resolveCount,
  resolveLength,
  splitClips,
  visibleCounts,
  visibleLengths,
  wholeSeconds,
  type ClipRange,
} from './splitMath'

/** The cases the backend tests use too, so both implementations agree. */
const cases = JSON.parse(
  readFileSync(resolve(process.cwd(), '..', 'shared', 'clip-split-cases.json'), 'utf-8'),
) as Cases

/** Shape of `shared/clip-split-cases.json`. */
interface Cases {
  visibleLengths: { total: number; expected: number[] }[]
  resolveLength: { selected: number; total: number; expected: number }[]
  availableCount: { total: number; length: number; start: number; expected: number }[]
  maxCount: { total: number; length: number; start: number; expected: number }[]
  visibleCounts: { max: number; expected: number[] }[]
  resolveCount: { selected: number; max: number; expected: number }[]
  split: { total: number; length: number; count: number; start: number; expected: number[][] }[]
  lastShort: { clips: number[][]; length: number; expected: boolean }[]
  manualClipError: { start: number; end: number; total: number; expected: string | null }[]
}

/** Turns `[[0, 30]]` into clip ranges. */
function ranges(pairs: number[][]): ClipRange[] {
  return pairs.map(([start, end]) => ({ start, end }))
}

describe('split math (shared cases with the backend)', () => {
  it.each(cases.visibleLengths)('visibleLengths %j', (c) => {
    expect(visibleLengths(c.total)).toEqual(c.expected)
  })
  it.each(cases.resolveLength)('resolveLength %j', (c) => {
    expect(resolveLength(c.selected, c.total)).toBe(c.expected)
  })
  it.each(cases.availableCount)('availableCount %j', (c) => {
    expect(availableCount(c.total, c.length, c.start)).toBe(c.expected)
  })
  it.each(cases.maxCount)('maxCount %j', (c) => {
    expect(maxCount(c.total, c.length, c.start)).toBe(c.expected)
  })
  it.each(cases.visibleCounts)('visibleCounts %j', (c) => {
    expect(visibleCounts(c.max)).toEqual(c.expected)
  })
  it.each(cases.resolveCount)('resolveCount %j', (c) => {
    expect(resolveCount(c.selected, c.max)).toBe(c.expected)
  })
  it.each(cases.split)('splitClips %j', (c) => {
    expect(splitClips(c.total, c.length, c.count, c.start)).toEqual(ranges(c.expected))
  })
  it.each(cases.lastShort)('lastClipIsShort %j', (c) => {
    expect(lastClipIsShort(ranges(c.clips), c.length)).toBe(c.expected)
  })
  it.each(cases.manualClipError)('manualClipError %j', (c) => {
    expect(manualClipError(c.start, c.end, c.total)).toBe(c.expected)
  })
})

describe('wholeSeconds', () => {
  it('rounds down and never goes negative or NaN', () => {
    expect(wholeSeconds(125.9)).toBe(125)
    expect(wholeSeconds(-3)).toBe(0)
    expect(wholeSeconds(Number.NaN)).toBe(0)
  })
})
