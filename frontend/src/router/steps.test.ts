import { describe, expect, it } from 'vitest'
import { STEP_KEYS, stepIndexOf } from './steps'

describe('stepIndexOf', () => {
  it('returns the position of every step in order', () => {
    expect(STEP_KEYS.map((key) => stepIndexOf(key))).toEqual([0, 1, 2, 3])
  })

  it('falls back to the first step for unknown or missing names', () => {
    expect(stepIndexOf('nope')).toBe(0)
    expect(stepIndexOf(undefined)).toBe(0)
  })
})
