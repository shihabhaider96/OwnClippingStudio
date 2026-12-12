import { flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/core/api/client'
import * as clipClient from '@/core/api/clipSettingsClient'
import * as client from '@/core/api/momentClient'
import * as jobs from '@/core/api/jobClient'
import { useClipSettingsStore } from '@/features/clip-settings/clipSettingsStore'
import { useSourceStore } from '@/features/source/sourceStore'
import { styleVideo } from '@/features/style/styleFixtures'
import { foundData, searchingData, unsearched } from './momentFixtures'
import { adjustWindow, estimateMinutes, searchFailure } from './momentText'
import { useMomentsStore } from './momentsStore'

/** The progress stream the store opened. */
let stream: { emit: (data: client.MomentsData) => void; lose: () => void; closed: boolean }

/** Fakes the backend, chooses a video and loads its moments. */
async function openStore(data = unsearched) {
  setActivePinia(createPinia())
  vi.spyOn(client, 'fetchMoments').mockImplementation(async (language, quality) => ({
    ...data,
    language: language ?? data.language,
    quality: quality ?? data.quality,
  }))
  vi.spyOn(jobs, 'fetchAppSettings').mockResolvedValue({
    keepDownloads: false,
    myLanguage: 'auto',
    hideBadWords: true,
  })
  vi.spyOn(client, 'findMoments').mockResolvedValue(searchingData)
  vi.spyOn(client, 'cancelSearch').mockResolvedValue({ ...unsearched, status: 'cancelled' })
  vi.spyOn(client, 'followSearch').mockImplementation((onData, onLost) => {
    stream = { emit: onData, lose: onLost, closed: false }
    return () => {
      stream.closed = true
    }
  })
  useSourceStore().source = styleVideo
  const store = useMomentsStore()
  await store.ensureLoaded()
  return store
}

describe('momentsStore', () => {
  afterEach(() => vi.restoreAllMocks())

  it('loads once and offers the stored choices', async () => {
    const store = await openStore()
    await store.ensureLoaded()
    expect(client.fetchMoments).toHaveBeenCalledTimes(1)
    expect([store.language, store.quality, store.clips]).toEqual(['auto', 'fast', []])
  })

  it('preselects the better model for Urdu and Hindi', async () => {
    const store = await openStore()
    await store.choose({ language: 'ur' })
    expect(store.quality).toBe('better')
    expect(client.fetchMoments).toHaveBeenLastCalledWith('ur', 'better')
    await store.choose({ quality: 'fast' })
    expect(store.quality).toBe('fast')
    const hindi = await openStore({ ...unsearched, language: 'hi' })
    expect(hindi.quality).toBe('better')
  })

  it('asks before downloading and follows the search', async () => {
    const store = await openStore()
    await store.find()
    expect([store.asking, vi.mocked(client.findMoments).mock.calls.length]).toEqual([true, 0])
    await store.find(true)
    expect(client.findMoments).toHaveBeenCalledWith('auto', 'fast', true, false)
    expect([store.asking, store.searching]).toEqual([false, true])
    stream.emit(foundData)
    expect([store.searching, store.moments.length]).toEqual([false, 2])
  })

  it('can be told not to download, and a running search can be stopped', async () => {
    const store = await openStore()
    await store.find()
    store.declineDownload()
    expect(store.asking).toBe(false)
    await store.find(true)
    await store.cancel()
    expect([stream.closed, store.data?.status]).toEqual([true, 'cancelled'])
  })

  it('turns the picked moments into clips in the order they happen', async () => {
    const store = await openStore({
      ...foundData,
      moments: foundData.moments.map((moment) => ({ ...moment, selected: true })),
    })
    expect(store.clips).toEqual([
      { start: 20, end: 41 },
      { start: 62, end: 104.5 },
    ])
  })

  it('filters the cards and selects only the shown ones', async () => {
    const store = await openStore(foundData)
    const select = vi.spyOn(client, 'selectMoments').mockResolvedValue(foundData)
    await store.selectShown(true)
    store.showCategory('tip')
    expect(store.shown.map((moment) => moment.id)).toEqual(['m2'])
    await store.selectShown(false)
    expect(select.mock.calls).toEqual([
      [null, true],
      [['m2'], false],
    ])
  })

  it('names a refused change and loses a stream with a message', async () => {
    const store = await openStore(foundData)
    vi.spyOn(client, 'changeMoment').mockRejectedValue(new ApiError(400, 'no', 'bad_moment_range'))
    expect(await store.change('m1', { first: 0, last: 90 })).toBe(false)
    expect(store.error).toBe('bad_moment_range')
    await store.find()
    stream.lose()
    expect(store.error).toBe('backend_unreachable')
  })

  it('asks the player to play a moment, again each time', async () => {
    const store = await openStore(foundData)
    store.play({ startMs: 1000, endMs: 4000 })
    const first = store.playing
    store.play({ startMs: 1000, endMs: 4000 })
    expect(first).toMatchObject({ seconds: 1, endSeconds: 4 })
    expect(store.playing?.token).not.toBe(first?.token)
  })

  it('forgets everything when another video is chosen', async () => {
    const store = await openStore(foundData)
    useSourceStore().source = { ...styleVideo, id: 'v2' }
    await flushPromises()
    expect([store.data, store.moments]).toEqual([null, []])
  })
})

describe('clip settings with found moments', () => {
  beforeEach(() => vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] }))
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('uses the picked moments as the clips and saves a new pick', async () => {
    vi.spyOn(clipClient, 'fetchClipSettings').mockResolvedValue(null)
    const save = vi.spyOn(clipClient, 'saveClipSettings').mockImplementation(async (data) => data)
    const moments = await openStore(foundData)
    const settings = useClipSettingsStore()
    await flushPromises()
    settings.setSplitMode('moments')
    await flushPromises()
    expect(settings.clips).toEqual([{ start: 62, end: 104.5 }])
    expect(settings.isValid).toBe(true)
    await vi.advanceTimersByTimeAsync(300)
    save.mockClear()
    vi.spyOn(client, 'changeMoment').mockResolvedValue({
      ...foundData,
      revision: 3,
      moments: foundData.moments.map((moment) => ({ ...moment, selected: false })),
    })
    await moments.toggle('m1', false)
    await vi.advanceTimersByTimeAsync(300)
    expect(settings.isValid).toBe(false)
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ splitMode: 'moments' }))
  })
})

describe('moment texts', () => {
  it('rounds estimates, knows failures and offers sentences around a moment', () => {
    expect([estimateMinutes(5), estimateMinutes(1520)]).toEqual([1, 25])
    expect([searchFailure('no_speech'), searchFailure('odd')]).toEqual(['no_speech', 'unexpected'])
    const sentences = Array.from({ length: 40 }, (_, index) => ({
      index,
      startMs: 0,
      endMs: 1,
      text: '',
    }))
    expect(adjustWindow(sentences, 20, 22).map((s) => s.index)).toEqual(
      Array.from({ length: 19 }, (_, i) => i + 12),
    )
    expect(adjustWindow(sentences, 1, 2)[0]?.index).toBe(0)
  })

  it('starts a never searched video with "My videos are usually in"', async () => {
    const store = await openStore()
    vi.mocked(jobs.fetchAppSettings).mockResolvedValue({
      keepDownloads: false,
      myLanguage: 'ur',
      hideBadWords: true,
    })
    useSourceStore().source = { ...styleVideo, id: 'another' }
    await flushPromises()
    await store.ensureLoaded()
    expect([store.language, store.quality]).toEqual(['ur', 'better'])
  })

  it('asks for new moments on purpose with "Search again" and keeps that through the question', async () => {
    const store = await openStore()
    await store.searchAgain()
    expect(store.asking).toBe(true)
    await store.confirmDownload()
    expect(client.findMoments).toHaveBeenCalledWith('auto', 'fast', true, true)
  })

  it('lowers the score limit with "Show more moments"', async () => {
    const store = await openStore()
    vi.spyOn(client, 'showMoreMoments').mockResolvedValue({ ...foundData, showMore: true })
    await store.showMore(true)
    expect(client.showMoreMoments).toHaveBeenCalledWith(true)
    expect(store.data?.showMore).toBe(true)
  })
})
