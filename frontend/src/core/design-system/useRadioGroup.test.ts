import { describe, expect, it } from 'vitest'
import { nextEnabledIndex, type RadioOption } from './useRadioGroup'

const options: RadioOption<number>[] = [
  { value: 1, label: 'a' },
  { value: 2, label: 'b', disabled: true },
  { value: 3, label: 'c' },
]

describe('nextEnabledIndex', () => {
  it('moves with the arrows, skips disabled options and wraps around', () => {
    expect(nextEnabledIndex(options, 0, 'ArrowRight')).toBe(2)
    expect(nextEnabledIndex(options, 2, 'ArrowRight')).toBe(0)
    expect(nextEnabledIndex(options, 0, 'ArrowLeft')).toBe(2)
    expect(nextEnabledIndex(options, 0, 'ArrowDown')).toBe(2)
  })

  it('jumps to the first and last enabled option with Home and End', () => {
    expect(nextEnabledIndex(options, 2, 'Home')).toBe(0)
    expect(nextEnabledIndex(options, 0, 'End')).toBe(2)
  })

  it('ignores other keys and returns null when nothing is enabled', () => {
    expect(nextEnabledIndex(options, 0, 'a')).toBeNull()
    expect(nextEnabledIndex([{ value: 1, label: 'x', disabled: true }], 0, 'ArrowRight')).toBeNull()
  })
})
