import { describe, expect, it } from 'vitest'
import { formatBytes } from './bytes'

describe('formatBytes', () => {
  it.each([
    [0, '0 B'],
    [-5, '0 B'],
    [Number.NaN, '0 B'],
    [512, '512 B'],
    [2048, '2 KB'],
    [320 * 1024 ** 2, '320 MB'],
    [1.5 * 1024 ** 3, '1.5 GB'],
    [3 * 1024 ** 3, '3 GB'],
    [5000 * 1024 ** 4, '5000 TB'],
  ])('formats %s as %s', (bytes, expected) => {
    expect(formatBytes(bytes)).toBe(expected)
  })
})
