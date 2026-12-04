import { flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import * as captionClient from '@/core/api/captionClient'
import * as clipClient from '@/core/api/clipSettingsClient'
import * as client from '@/core/api/styleClient'
import type { PreviewState } from '@/core/api/styleClient'
import { noCaptions } from '@/features/captions/captionFixtures'
import { useSourceStore } from '@/features/source/sourceStore'
import { styleVideo } from './styleFixtures'
import { PREVIEW_DELAY_MS, useStyleStore } from './styleStore'
import { limitText, partToShow } from './templates'

/** The previews the backend was asked to follow, newest last. */
let streams: { id: string; emit: (status: PreviewState['status']) => void; closed: boolean }[]

/** Fakes the backend and returns a loaded store with the screen open. */
async function openStore() {
  setActivePinia(createPinia())
  streams = []
  let counter = 0
  vi.spyOn(clipClient, 'fetchClipSettings').mockResolvedValue(null)
  vi.spyOn(clipClient, 'saveClipSettings').mockImplementation(async (data) => data)
  vi.spyOn(client, 'saveStyle').mockImplementation(async (data) => data)
  vi.spyOn(client, 'cancelPreview').mockResolvedValue()
  vi.spyOn(captionClient, 'fetchCaptions').mockResolvedValue(noCaptions)
  vi.spyOn(client, 'startPreview').mockImplementation(async () => ({
    id: `p${(counter += 1)}`,
    status: 'waiting',
    error: null,
  }))
  vi.spyOn(client, 'followPreview').mockImplementation((id, onState) => {
    const stream = {
      id,
      closed: false,
      emit: (status: PreviewState['status']) => onState({ id, status, error: null }),
    }
    streams.push(stream)
    return () => {
      stream.closed = true
    }
  })
  useSourceStore().source = styleVideo
  const store = useStyleStore()
  store.openPreview('Sample words')
  await flushPromises()
  return store
}

/** Lets watchers run and the debounce pass. */
async function settle(milliseconds = PREVIEW_DELAY_MS): Promise<void> {
  await nextTick()
  await vi.advanceTimersByTimeAsync(milliseconds)
  await flushPromises()
}

describe('templates', () => {
  it('shows the other part when the preferred one has no template', () => {
    expect(partToShow('intro', 'none', 'fade_out', 'none')).toBe('outro')
    expect(partToShow('outro', 'fade_in', 'none', 'none')).toBe('intro')
    expect(partToShow('intro', 'none', 'none', 'none')).toBe('intro')
    expect(partToShow('outro', 'fade_in', 'fade_out', 'none')).toBe('outro')
    expect(partToShow('intro', 'none', 'none', 'boxed')).toBe('captions')
    expect(partToShow('captions', 'fade_in', 'none', 'boxed')).toBe('captions')
    expect(partToShow('captions', 'fade_in', 'none', 'none')).toBe('intro')
    expect(partToShow('captions', 'none', 'none', 'none')).toBe('intro')
  })

  it('limits a text to 40 characters, counting emoji as one', () => {
    expect(limitText('x'.repeat(50))).toHaveLength(40)
    expect(Array.from(limitText('🎬'.repeat(41)))).toHaveLength(40)
  })
})

describe('styleStore', () => {
  beforeEach(() => vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] }))
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('starts without a style and renders nothing', async () => {
    vi.spyOn(client, 'fetchStyle').mockResolvedValue(null)
    const store = await openStore()
    await settle()
    expect([store.intro, store.outro, store.previewPhase]).toEqual(['none', 'none', 'idle'])
    expect(client.startPreview).not.toHaveBeenCalled()
  })

  it('gets the saved style of the video back and previews it', async () => {
    vi.spyOn(client, 'fetchStyle').mockResolvedValue({
      sourceId: styleVideo.id,
      intro: 'none',
      outro: 'part_teaser',
      introText: '',
      outroText: 'Soon',
      captions: { ...captionClient.DEFAULT_CAPTION_SETTINGS },
      aiHook: true,
      coldOpen: false,
    })
    const store = await openStore()
    await settle()
    expect([store.outro, store.outroText, store.part]).toEqual(['part_teaser', 'Soon', 'outro'])
    expect(client.startPreview).toHaveBeenCalledWith(
      'outro',
      expect.objectContaining({ outro: 'part_teaser' }),
      'Sample words',
    )
  })

  it('waits 800 ms after the last change, so typing renders once', async () => {
    vi.spyOn(client, 'fetchStyle').mockResolvedValue(null)
    const store = await openStore()
    store.setIntro('hook_text')
    await settle(500)
    store.setIntroText('Hel')
    await settle(500)
    store.setIntroText('Hello')
    await settle(799)
    expect(client.startPreview).not.toHaveBeenCalled()
    await settle(1)
    expect(client.startPreview).toHaveBeenCalledOnce()
    expect(client.saveStyle).toHaveBeenLastCalledWith(
      expect.objectContaining({ intro: 'hook_text', introText: 'Hello' }),
    )
  })

  it('cancels the old render on a change and keeps the last video visible', async () => {
    vi.spyOn(client, 'fetchStyle').mockResolvedValue(null)
    const store = await openStore()
    store.setIntro('hook_text')
    await settle()
    streams[0].emit('rendering')
    streams[0].emit('ready')
    expect(store.previewSrc).toBe('/api/style/preview/p1/file')
    expect(client.cancelPreview).not.toHaveBeenCalled()

    store.setIntroText('a')
    await settle()
    store.setIntroText('ab')
    await nextTick()
    expect(client.cancelPreview).toHaveBeenCalledOnce()
    expect(streams[1].closed).toBe(true)
    expect(store.previewSrc).toBe('/api/style/preview/p1/file')
    expect(store.previewPhase).toBe('preparing')
    streams[1].emit('ready') // a late answer of the cancelled render is ignored
    expect(store.previewSrc).toBe('/api/style/preview/p1/file')
    await settle()
    streams[2].emit('ready')
    expect(store.previewSrc).toBe('/api/style/preview/p3/file')
    expect(store.previewPhase).toBe('idle')
  })

  it('does not render again for a change of the part that is not shown', async () => {
    vi.spyOn(client, 'fetchStyle').mockResolvedValue(null)
    const store = await openStore()
    store.setOutro('follow_for_more')
    store.setIntro('fade_in')
    await settle()
    store.showPart('intro')
    await settle()
    expect(client.startPreview).toHaveBeenCalledOnce()
  })

  it('shows a failure and renders again on "Try again"', async () => {
    vi.spyOn(client, 'fetchStyle').mockResolvedValue(null)
    const store = await openStore()
    store.setIntro('fade_in')
    await settle()
    streams[0].emit('failed')
    expect(store.previewPhase).toBe('failed')
    store.retryPreview()
    await settle()
    expect(client.startPreview).toHaveBeenCalledTimes(2)
  })

  it('cancels the render when the screen closes', async () => {
    vi.spyOn(client, 'fetchStyle').mockResolvedValue(null)
    const store = await openStore()
    store.setIntro('fade_in')
    await settle()
    store.closePreview()
    await nextTick()
    expect(client.cancelPreview).toHaveBeenCalledOnce()
    expect(store.previewPhase).toBe('idle')
  })

  it('previews the captions when their look changes, not when only the file switch does', async () => {
    vi.spyOn(client, 'fetchStyle').mockResolvedValue(null)
    const store = await openStore()
    store.setCaptions({ template: 'classic' })
    await settle()
    expect(store.part).toBe('captions')
    expect(client.startPreview).toHaveBeenLastCalledWith(
      'captions',
      expect.objectContaining({ captions: expect.objectContaining({ template: 'classic' }) }),
      'Sample words',
    )
    store.setCaptions({ saveSubtitleFile: true })
    await settle()
    expect(client.startPreview).toHaveBeenCalledOnce()
    store.setCaptions({ size: 'large' })
    await settle()
    expect(client.startPreview).toHaveBeenCalledTimes(2)
    expect(client.saveStyle).toHaveBeenLastCalledWith(
      expect.objectContaining({
        captions: expect.objectContaining({ size: 'large', saveSubtitleFile: true }),
      }),
    )
    store.setCaptions({ template: 'none' })
    await settle()
    expect([store.part, store.previewSrc]).toEqual(['intro', null])
  })

  it('reports a style that could not be saved', async () => {
    vi.spyOn(client, 'fetchStyle').mockResolvedValue(null)
    const store = await openStore()
    vi.mocked(client.saveStyle).mockRejectedValue(new Error('boom'))
    expect(await store.saveNow()).toBe(false)
    expect(store.saveError).toBe('unknown')
  })
})
