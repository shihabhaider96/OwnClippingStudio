import { flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as client from '@/core/api/captionClient'
import { ApiError, BACKEND_UNREACHABLE } from '@/core/api/client'
import * as clipClient from '@/core/api/clipSettingsClient'
import { useSourceStore } from '@/features/source/sourceStore'
import { styleVideo } from '@/features/style/styleFixtures'
import { noCaptions, writingCaptions, writtenCaptions } from './captionFixtures'
import { useCaptionStore } from './captionStore'

/** The progress stream the store opened. */
let stream: { emit: (data: client.CaptionsData) => void; lose: () => void; closed: boolean }

/** Fakes the backend, chooses a video and opens the Style screen. */
async function openStore(captions = noCaptions) {
  setActivePinia(createPinia())
  vi.spyOn(clipClient, 'fetchClipSettings').mockResolvedValue(null)
  vi.spyOn(clipClient, 'saveClipSettings').mockImplementation(async (data) => data)
  vi.spyOn(client, 'fetchCaptions').mockResolvedValue(captions)
  vi.spyOn(client, 'followCaptions').mockImplementation((onData, onLost) => {
    stream = { emit: onData, lose: onLost, closed: false }
    return () => {
      stream.closed = true
    }
  })
  useSourceStore().source = styleVideo
  const store = useCaptionStore()
  store.open()
  await flushPromises()
  return store
}

describe('captionStore', () => {
  afterEach(() => vi.restoreAllMocks())

  it('reads the captions when the Style screen opens', async () => {
    const store = await openStore(writtenCaptions)
    expect([store.usable, store.lineCount, store.revision, store.writing]).toEqual([
      true,
      3,
      3,
      false,
    ])
    expect(client.followCaptions).not.toHaveBeenCalled()
  })

  it('does not call outdated captions usable', async () => {
    const store = await openStore({ ...writtenCaptions, outdated: true, clips: [] })
    expect(store.usable).toBe(false)
  })

  it('follows a running job until it is done', async () => {
    const store = await openStore(writingCaptions)
    expect(store.writing).toBe(true)
    stream.emit(writtenCaptions)
    expect([store.writing, store.lineCount]).toEqual([false, 3])
  })

  it('stops listening when the screen closes, and says when the stream breaks', async () => {
    const store = await openStore(writingCaptions)
    stream.lose()
    expect(store.error).toBe(BACKEND_UNREACHABLE)
    vi.spyOn(client, 'generateCaptions').mockResolvedValue(writingCaptions)
    await store.generate()
    store.close()
    expect(stream.closed).toBe(true)
  })

  it('keeps the reason a change was refused', async () => {
    const store = await openStore(writtenCaptions)
    vi.spyOn(client, 'editCaptionLine').mockRejectedValue(
      new ApiError(409, 'outdated', 'captions_outdated'),
    )
    expect(await store.edit(1, 0, 'x', 0)).toBe(false)
    expect(store.error).toBe('captions_outdated')
    vi.mocked(client.editCaptionLine).mockResolvedValue(writtenCaptions)
    expect(await store.edit(1, 0, 'x', 0)).toBe(true)
    expect(store.error).toBeNull()
  })

  it('forgets the captions of the video before', async () => {
    const store = await openStore(writtenCaptions)
    store.close()
    useSourceStore().source = { ...styleVideo, id: 'v2' }
    await flushPromises()
    expect(store.data).toBeNull()
  })
})
