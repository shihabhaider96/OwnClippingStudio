import { describe, expect, it } from 'vitest'
import { clamp, moveHandle } from './range'

describe('clamp', () => {
  it('limits to the interval and lets the lower bound win when inverted', () => {
    expect(clamp(5, 0, 10)).toBe(5)
    expect(clamp(-1, 0, 10)).toBe(0)
    expect(clamp(11, 0, 10)).toBe(10)
    expect(clamp(5, 8, 3)).toBe(8)
  })
})

describe('moveHandle', () => {
  const range = { start: 10, end: 40 }

  it('moves a handle freely inside the allowed area', () => {
    expect(moveHandle(range, 'start', 20, 100, 5)).toEqual({ start: 20, end: 40 })
    expect(moveHandle(range, 'end', 60, 100, 5)).toEqual({ start: 10, end: 60 })
  })

  it('stops the start handle minLength before the end and at 0', () => {
    expect(moveHandle(range, 'start', 90, 100, 5).start).toBe(35)
    expect(moveHandle(range, 'start', -4, 100, 5).start).toBe(0)
  })

  it('stops the end handle minLength after the start and at the duration', () => {
    expect(moveHandle(range, 'end', 0, 100, 5).end).toBe(15)
    expect(moveHandle(range, 'end', 500, 100, 5).end).toBe(100)
  })
})
