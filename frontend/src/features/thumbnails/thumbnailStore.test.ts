import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/core/api/client'
import * as client from '@/core/api/thumbnailClient'
import { makeThumbnail } from './thumbnailFixtures'
import { TEXT_DEBOUNCE_MS, useThumbnailStore } from './thumbnailStore'

const list = { items: [makeThumbnail(1), makeThumbnail(2, { status: 'none' })], busy: false }

/** A store that has read the list of job `j1`. */
async function loaded() {
  vi.spyOn(client, 'fetchThumbnails').mockResolvedValue(list)
  const store = useThumbnailStore()
  await store.load('j1')
  return store
}

describe('thumbnailStore', () => {
  beforeEach(() => setActivePinia(createPinia()))
  afterEach(() => {
    vi.restoreAllMocks()
    vi.useRealTimers()
  })

  it('counts the clips without a thumbnail', async () => {
    expect((await loaded()).missingCount).toBe(1)
  })

  it('draws a chosen frame at once and typed text after a pause, once', async () => {
    const store = await loaded()
    const change = vi
      .spyOn(client, 'changeThumbnail')
      .mockImplementation(async (_job, position, design) => makeThumbnail(position, design))
    await store.edit(1, { frame: 2 })
    expect(change).toHaveBeenLastCalledWith('j1', 1, expect.objectContaining({ frame: 2 }))

    vi.useFakeTimers()
    await store.edit(1, { text: 'Bi' })
    await store.edit(1, { text: 'Big day' })
    expect(store.designFor(1)?.text).toBe('Big day')
    expect(change).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(TEXT_DEBOUNCE_MS)
    expect(change).toHaveBeenCalledTimes(2)
    expect(change).toHaveBeenLastCalledWith('j1', 1, {
      frame: 2,
      template: 'big_bottom',
      text: 'Big day',
      highlight: null,
    })
  })

  it('keeps the choice and reports a failed drawing', async () => {
    const store = await loaded()
    vi.spyOn(client, 'changeThumbnail').mockRejectedValue(
      new ApiError(500, 'x', 'thumbnail_render_failed'),
    )
    await store.edit(1, { template: 'boxed' })
    expect(store.error).toBe('thumbnail_render_failed')
    expect(store.designFor(1)?.template).toBe('boxed')
  })

  it('follows the stream while thumbnails are being made', async () => {
    const store = await loaded()
    const stop = vi.fn()
    const follow = vi.spyOn(client, 'followThumbnails').mockReturnValue(stop)
    vi.spyOn(client, 'makeThumbnails').mockResolvedValue({ ...list, busy: true })
    await store.make()
    expect(store.busy).toBe(true)
    follow.mock.calls[0][1]({ items: [makeThumbnail(1), makeThumbnail(2)], busy: false })
    expect(store.missingCount).toBe(0)
    expect(stop).toHaveBeenCalled()
  })
})
