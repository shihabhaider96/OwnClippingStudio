import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'
import { useDebouncedValue } from './useDebouncedValue'

describe('useDebouncedValue', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('follows the source only after it stayed still', async () => {
    const live = ref(1)
    const scope = effectScope()
    const settled = scope.run(() => useDebouncedValue(() => live.value, 300))!
    live.value = 2
    await nextTick()
    live.value = 3
    await nextTick()
    vi.advanceTimersByTime(299)
    expect(settled.value).toBe(1)
    vi.advanceTimersByTime(2)
    expect(settled.value).toBe(3)
    scope.stop()
  })
})
