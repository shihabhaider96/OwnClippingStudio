import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/core/api/client'
import * as client from '@/core/api/sourceClient'
import type { SourceInfo } from '@/core/api/sourceClient'
import { useSourceStore } from './sourceStore'

/** A normal, clippable video. */
function makeSource(overrides: Partial<SourceInfo> = {}): SourceInfo {
  return {
    id: 'a1',
    kind: 'link',
    title: 'Talk',
    channel: 'Chan',
    durationSeconds: 3600,
    thumbnailUrl: null,
    liveStatus: 'not_live',
    isClippable: true,
    url: 'https://a.com/v',
    youtubeVideoId: null,
    extractor: 'Generic',
    availableHeights: [],
    width: 1920,
    height: 1080,
    isVertical: false,
    fileName: null,
    fileSizeBytes: null,
    folder: null,
    filePath: null,
    ...overrides,
  }
}

describe('sourceStore in two tabs', () => {
  beforeEach(() => setActivePinia(createPinia()))
  afterEach(() => vi.restoreAllMocks())

  it('takes over a video chosen in another tab and its removal', async () => {
    const read = vi.spyOn(client, 'fetchCurrentSource').mockResolvedValue(null)
    const store = useSourceStore()
    await store.restore()
    const other = { id: 'other', kind: 'link', url: 'https://a.com/o' } as client.SourceInfo
    read.mockResolvedValue(other)
    await store.sync()
    expect([store.source?.id, store.linkDraft, store.phase]).toEqual([
      'other',
      'https://a.com/o',
      'ready',
    ])
    read.mockResolvedValue(null)
    await store.sync()
    expect([store.source, store.phase]).toEqual([null, 'idle'])
  })
})

describe('sourceStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it('reads a link and becomes ready', async () => {
    vi.spyOn(client, 'readLink').mockResolvedValue(makeSource())
    const store = useSourceStore()
    const pending = store.submitLink('  https://a.com/v ')
    expect(store.phase).toBe('reading')
    await pending
    expect(client.readLink).toHaveBeenCalledWith('https://a.com/v')
    expect(store.phase).toBe('ready')
    expect(store.canContinue).toBe(true)
  })

  it('ignores empty text', async () => {
    const spy = vi.spyOn(client, 'readLink')
    const store = useSourceStore()
    await store.submitLink('   ')
    expect(spy).not.toHaveBeenCalled()
    expect(store.phase).toBe('idle')
  })

  it('blocks the next step for a stream that is still live', async () => {
    vi.spyOn(client, 'readLink').mockResolvedValue(
      makeSource({ liveStatus: 'is_live', isClippable: false, durationSeconds: null }),
    )
    const store = useSourceStore()
    await store.submitLink('https://a.com/live')
    expect(store.streamRunning).toBe(true)
    expect(store.canContinue).toBe(false)
  })

  it('lets a finished live stream continue like a normal video', async () => {
    vi.spyOn(client, 'readLink').mockResolvedValue(makeSource({ liveStatus: 'was_live' }))
    const store = useSourceStore()
    await store.submitLink('https://a.com/v')
    expect(store.streamRunning).toBe(false)
    expect(store.canContinue).toBe(true)
  })

  it('turns backend error codes into a friendly error state and keeps the old video', async () => {
    const readLink = vi.spyOn(client, 'readLink')
    readLink.mockResolvedValueOnce(makeSource())
    const store = useSourceStore()
    await store.submitLink('https://a.com/1')
    readLink.mockRejectedValueOnce(new ApiError(403, 'x', 'login_required', 'Sign in'))
    await store.submitLink('https://a.com/2')
    expect(store.phase).toBe('error')
    expect(store.error).toEqual({ code: 'login_required', detail: 'Sign in' })
    expect(store.source?.url).toBe('https://a.com/v')
  })

  it('maps unknown codes and non-API errors to "unknown"', async () => {
    const store = useSourceStore()
    vi.spyOn(client, 'readLink').mockRejectedValueOnce(new ApiError(500, 'x', 'weird'))
    await store.submitLink('https://a.com/1')
    expect(store.error?.code).toBe('unknown')
    vi.spyOn(client, 'readLink').mockRejectedValueOnce(new Error('boom'))
    await store.submitLink('https://a.com/1')
    expect(store.error).toEqual({ code: 'unknown', detail: 'boom' })
  })

  it('ignores a slow older answer when a newer request was made', async () => {
    let finishFirst: (value: SourceInfo) => void = () => {}
    const readLink = vi.spyOn(client, 'readLink')
    readLink.mockReturnValueOnce(new Promise((resolve) => (finishFirst = resolve)))
    readLink.mockResolvedValueOnce(makeSource({ title: 'Second' }))
    const store = useSourceStore()
    const first = store.submitLink('https://a.com/1')
    await store.submitLink('https://a.com/2')
    finishFirst(makeSource({ title: 'First' }))
    await first
    expect(store.source?.title).toBe('Second')
  })

  it('restores the session source and fills the link field', async () => {
    vi.spyOn(client, 'fetchCurrentSource').mockResolvedValue(makeSource())
    const store = useSourceStore()
    await store.restore()
    expect(store.phase).toBe('ready')
    expect(store.linkDraft).toBe('https://a.com/v')
  })

  it('stays idle when the session has no source', async () => {
    vi.spyOn(client, 'fetchCurrentSource').mockResolvedValue(null)
    const store = useSourceStore()
    await store.restore()
    expect(store.phase).toBe('idle')
  })

  it('keeps the current video when the file dialog is cancelled', async () => {
    vi.spyOn(client, 'readLink').mockResolvedValue(makeSource())
    vi.spyOn(client, 'pickLocalFile').mockResolvedValue(null)
    const store = useSourceStore()
    await store.submitLink('https://a.com/v')
    await store.pickFile()
    expect(store.phase).toBe('ready')
    expect(store.source?.title).toBe('Talk')
  })

  it('uses a picked file', async () => {
    vi.spyOn(client, 'pickLocalFile').mockResolvedValue(
      makeSource({ kind: 'file', url: null, title: 'holiday' }),
    )
    const store = useSourceStore()
    await store.pickFile()
    expect(store.source?.kind).toBe('file')
    expect(store.canContinue).toBe(true)
  })

  it('clears the source and the link field', async () => {
    vi.spyOn(client, 'readLink').mockResolvedValue(makeSource())
    vi.spyOn(client, 'clearCurrentSource').mockResolvedValue()
    const store = useSourceStore()
    await store.submitLink('https://a.com/v')
    await store.clear()
    expect(store.source).toBeNull()
    expect(store.linkDraft).toBe('')
    expect(store.phase).toBe('idle')
  })

  it('updates yt-dlp, reads the link again and remembers the version', async () => {
    const readLink = vi.spyOn(client, 'readLink')
    readLink.mockRejectedValueOnce(new ApiError(502, 'x', 'ytdlp_outdated'))
    readLink.mockResolvedValueOnce(makeSource())
    vi.spyOn(client, 'updateYtDlp').mockResolvedValue('2099.01.01')
    const store = useSourceStore()
    store.linkDraft = 'https://a.com/v'
    await store.submitLink(store.linkDraft)
    expect(store.error?.code).toBe('ytdlp_outdated')
    await store.updateReader()
    expect(store.phase).toBe('ready')
    expect(store.updatedVersion).toBe('2099.01.01')
    expect(store.updatingYtDlp).toBe(false)
  })

  it('shows the update error when updating fails', async () => {
    vi.spyOn(client, 'updateYtDlp').mockRejectedValue(new ApiError(500, 'x', 'update_failed'))
    const store = useSourceStore()
    await store.updateReader()
    expect(store.error?.code).toBe('update_failed')
    expect(store.updatingYtDlp).toBe(false)
  })

  describe('only one source looks chosen', () => {
    const file = makeSource({
      id: 'f1',
      kind: 'file',
      url: null,
      title: 'holiday',
      fileName: 'holiday.mp4',
    })

    it('empties the link field when a file is chosen', async () => {
      vi.spyOn(client, 'readLink').mockResolvedValue(makeSource())
      vi.spyOn(client, 'pickLocalFile').mockResolvedValue(file)
      const store = useSourceStore()
      store.linkDraft = 'https://a.com/v'
      await store.submitLink(store.linkDraft)
      await store.pickFile()
      expect(store.linkDraft).toBe('')
      expect(store.source?.id).toBe('f1')
    })

    it('keeps the link field when the file dialog is cancelled', async () => {
      vi.spyOn(client, 'readLink').mockResolvedValue(makeSource())
      vi.spyOn(client, 'pickLocalFile').mockResolvedValue(null)
      const store = useSourceStore()
      store.linkDraft = 'https://a.com/v'
      await store.submitLink(store.linkDraft)
      await store.pickFile()
      expect(store.linkDraft).toBe('https://a.com/v')
      expect(store.source?.kind).toBe('link')
    })

    it('drops the old file as soon as a link is read, even when the link fails', async () => {
      vi.spyOn(client, 'pickLocalFile').mockResolvedValue(file)
      vi.spyOn(client, 'readLink').mockRejectedValue(new ApiError(404, 'x', 'unavailable'))
      const store = useSourceStore()
      await store.pickFile()
      const pending = store.submitLink('https://a.com/v')
      expect(store.source).toBeNull()
      await pending
      expect(store.source).toBeNull()
      expect(store.error?.code).toBe('unavailable')
    })

    it('replaces the file by the link when it is read', async () => {
      vi.spyOn(client, 'pickLocalFile').mockResolvedValue(file)
      vi.spyOn(client, 'readLink').mockResolvedValue(makeSource())
      const store = useSourceStore()
      await store.pickFile()
      await store.submitLink('https://a.com/v')
      expect(store.source?.kind).toBe('link')
    })

    it('restores a file without filling the link field, and a link with it', async () => {
      const fetchSource = vi.spyOn(client, 'fetchCurrentSource')
      const store = useSourceStore()
      fetchSource.mockResolvedValue(file)
      store.linkDraft = 'old'
      await store.restore()
      expect(store.linkDraft).toBe('')
      fetchSource.mockResolvedValue(makeSource())
      await store.restore()
      expect(store.linkDraft).toBe('https://a.com/v')
    })
  })
})
