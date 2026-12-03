import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { ApiError } from '@/core/api/client'
import * as client from '@/core/api/clipSettingsClient'
import type { ClipSettingsData } from '@/core/api/clipSettingsClient'
import type { SourceInfo } from '@/core/api/sourceClient'
import { useSourceStore } from '@/features/source/sourceStore'
import { useClipSettingsStore } from './clipSettingsStore'

/** A normal, clippable video of `seconds` seconds. */
function makeSource(seconds: number, overrides: Partial<SourceInfo> = {}): SourceInfo {
  return {
    id: 'v1',
    kind: 'link',
    title: 'Talk',
    channel: null,
    durationSeconds: seconds,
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

/** Creates the stores with a video already chosen and its (empty) saved settings loaded. */
async function setup(source: SourceInfo, saved: ClipSettingsData | null = null) {
  setActivePinia(createPinia())
  vi.spyOn(client, 'fetchClipSettings').mockResolvedValue(saved)
  const save = vi.spyOn(client, 'saveClipSettings').mockImplementation(async (data) => data)
  const sources = useSourceStore()
  const store = useClipSettingsStore()
  sources.source = source
  await nextTick()
  await vi.advanceTimersByTimeAsync(0)
  return { sources, store, save }
}

describe('clipSettingsStore', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('starts a new video with 5 clips of 30 seconds, fit with blur, and saves that', async () => {
    const { store, save } = await setup(makeSource(3600))
    expect(store.loaded).toBe(true)
    expect(store.splitMode).toBe('auto')
    expect(store.lengthSeconds).toBe(30)
    expect(store.clipCount).toBe(5)
    expect(store.outputMode).toBe('fit_blur')
    expect(store.clips).toHaveLength(5)
    expect(store.isValid).toBe(true)
    await vi.advanceTimersByTimeAsync(300)
    expect(save).toHaveBeenCalledOnce()
  })

  it('hides presets that are not shorter than the video and falls back to the longest visible', async () => {
    const { store } = await setup(makeSource(60))
    expect(store.lengthChips).toEqual([15, 30, 45])
    store.chooseLength(90)
    expect(store.lengthSeconds).toBe(45)
  })

  it('shows only the counts that fit and limits the count', async () => {
    const { store } = await setup(makeSource(100))
    expect(store.maxClips).toBe(4)
    expect(store.countChips).toEqual([2])
    expect(store.clipCount).toBe(4)
    store.setClipCount(50)
    expect(store.clipCount).toBe(4)
    store.chooseLength(15)
    store.useAll()
    expect(store.clipCount).toBe(7)
  })

  it('caps the clip count at 100', async () => {
    const { store } = await setup(makeSource(4 * 3600))
    store.chooseLength(15)
    store.useAll()
    expect(store.clipCount).toBe(100)
  })

  it('supports a custom length and warns when the last clip is shorter', async () => {
    const { store } = await setup(makeSource(100))
    store.chooseLength('custom')
    store.setCustomLength(40)
    expect(store.customLength).toBe(true)
    store.useAll()
    expect(store.clips).toEqual([
      { start: 0, end: 40 },
      { start: 40, end: 80 },
      { start: 80, end: 100 },
    ])
    expect(store.lastShort).toBe(true)
    store.setCustomLength(500)
    expect(store.lengthSeconds).toBe(100)
  })

  it('moves the start point and drops clips that no longer fit', async () => {
    const { store } = await setup(makeSource(100))
    store.setClipCount(4)
    store.setStartFrom(70)
    expect(store.clips).toEqual([{ start: 70, end: 100 }])
    expect(store.clipCount).toBe(1)
    store.setStartFrom(5000)
    expect(store.startFrom).toBe(99)
  })

  it('gives the saved settings of the same video back after a reload', async () => {
    const saved: ClipSettingsData = {
      sourceId: 'v1',
      splitMode: 'auto',
      lengthSeconds: 37,
      clipCount: 3,
      startFrom: 10,
      manualClips: [],
      outputMode: 'center_crop',
      cropPosition: 20,
    }
    const { store } = await setup(makeSource(3600), saved)
    expect(store.lengthSeconds).toBe(37)
    expect(store.customLength).toBe(true)
    expect(store.clipCount).toBe(3)
    expect(store.startFrom).toBe(10)
    expect(store.outputMode).toBe('center_crop')
    expect(store.cropPosition).toBe(20)
  })

  it('starts again from the defaults when another video is chosen', async () => {
    const { store, sources } = await setup(makeSource(3600))
    store.setClipCount(10)
    sources.source = makeSource(3600, { id: 'v2' })
    await nextTick()
    await vi.advanceTimersByTimeAsync(0)
    expect(store.clipCount).toBe(5)
  })

  it('keeps a vertical video as it is: only Original', async () => {
    const { store } = await setup(makeSource(600, { width: 720, height: 1280, isVertical: true }))
    expect(store.sourceVertical).toBe(true)
    expect(store.outputMode).toBe('original')
    store.setOutputMode('center_crop')
    expect(store.outputMode).toBe('original')
  })

  it('clamps the crop position', async () => {
    const { store } = await setup(makeSource(600))
    store.setCropPosition(250)
    expect(store.cropPosition).toBe(100)
  })

  it('adds, edits and deletes manual clips and seeks to a clip start', async () => {
    const { store } = await setup(makeSource(100))
    store.setSplitMode('manual')
    expect(store.manualClips).toEqual([{ start: 0, end: 30 }])
    expect(store.selectedIndex).toBe(0)
    store.addManualClip()
    expect(store.manualClips[1]).toEqual({ start: 30, end: 60 })
    store.updateManualClip(1, { start: 40 })
    expect(store.seek?.seconds).toBe(40)
    store.selectClip(0)
    expect(store.seek).toMatchObject({ seconds: 0 })
    store.removeManualClip(0)
    expect(store.manualClips).toEqual([{ start: 40, end: 60 }])
    expect(store.selectedIndex).toBeNull()
  })

  it('flags a bad manual clip and blocks the next step', async () => {
    const { store } = await setup(makeSource(100))
    store.setSplitMode('manual')
    store.updateManualClip(0, { end: 0 })
    expect(store.manualErrors).toEqual(['clip_not_before_end'])
    expect(store.isValid).toBe(false)
    store.updateManualClip(0, { end: 500 })
    expect(store.manualErrors).toEqual(['clip_out_of_range'])
    store.updateManualClip(0, { end: 20 })
    expect(store.isValid).toBe(true)
  })

  it('does not allow more than 100 manual clips', async () => {
    const { store } = await setup(makeSource(1000))
    store.setSplitMode('manual')
    for (let i = 0; i < 150; i += 1) store.addManualClip()
    expect(store.manualClips).toHaveLength(100)
  })

  it('saves many quick changes as one request', async () => {
    const { store, save } = await setup(makeSource(3600))
    await vi.advanceTimersByTimeAsync(300)
    save.mockClear()
    store.setClipCount(2)
    store.setClipCount(3)
    store.setClipCount(4)
    await vi.advanceTimersByTimeAsync(300)
    expect(save).toHaveBeenCalledOnce()
    expect(save.mock.calls[0][0]).toMatchObject({ sourceId: 'v1', clipCount: 4 })
  })

  it('shows the code when the backend refuses the settings', async () => {
    const { store, save } = await setup(makeSource(3600))
    save.mockRejectedValue(new ApiError(422, 'x', 'bad_count'))
    store.setClipCount(3)
    await vi.advanceTimersByTimeAsync(300)
    expect(store.saveError).toBe('bad_count')
    save.mockResolvedValue({} as ClipSettingsData)
    store.setClipCount(2)
    await vi.advanceTimersByTimeAsync(300)
    expect(store.saveError).toBeNull()
  })

  it('maps an unknown error to "unknown" and forgets everything without a video', async () => {
    const { store, sources, save } = await setup(makeSource(3600))
    save.mockRejectedValue(new Error('boom'))
    store.setClipCount(3)
    await vi.advanceTimersByTimeAsync(300)
    expect(store.saveError).toBe('unknown')
    sources.source = null
    await nextTick()
    expect(store.loaded).toBe(false)
    expect(store.saveError).toBeNull()
    expect(store.isValid).toBe(false)
  })
})
