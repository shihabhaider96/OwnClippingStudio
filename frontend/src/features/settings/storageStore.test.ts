import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/core/api/client'
import * as storage from '@/core/api/storageClient'
import { sampleFolders, sampleGraphics } from './storageFixtures'
import { useStorageStore } from './storageStore'

const moving: storage.FoldersData = {
  ...sampleFolders,
  move: { status: 'moving', percent: 10, target: 'E:\\Work', error: null },
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.restoreAllMocks()
  vi.spyOn(storage, 'fetchFolders').mockResolvedValue(sampleFolders)
  vi.spyOn(storage, 'fetchGraphics').mockResolvedValue(sampleGraphics)
})

afterEach(() => {
  vi.useRealTimers()
})

describe('storageStore', () => {
  it('reads the folders and the card when the panel opens', async () => {
    const store = useStorageStore()
    await store.open()
    expect(store.folders).toEqual(sampleFolders)
    expect(store.graphics).toEqual(sampleGraphics)
  })

  it('changes nothing when the folder dialog is closed', async () => {
    vi.spyOn(storage, 'pickFolder').mockResolvedValue(null)
    const change = vi.spyOn(storage, 'chooseClipsFolder')
    const store = useStorageStore()
    await store.choose('clips')
    expect(change).not.toHaveBeenCalled()
    expect(store.changing).toBeNull()
  })

  it('uses the chosen clips folder', async () => {
    vi.spyOn(storage, 'pickFolder').mockResolvedValue('E:\\Clips')
    const change = vi.spyOn(storage, 'chooseClipsFolder').mockResolvedValue(sampleFolders)
    const store = useStorageStore()
    await store.choose('clips')
    expect(change).toHaveBeenCalledWith('E:\\Clips')
  })

  it('follows a move and reads the folders again at its end', async () => {
    vi.spyOn(storage, 'pickFolder').mockResolvedValue('E:\\Work')
    vi.spyOn(storage, 'moveWorkFolder').mockResolvedValue(moving)
    let report: (move: storage.MoveData) => void = () => undefined
    const stop = vi.fn()
    vi.spyOn(storage, 'followMove').mockImplementation((onMove) => {
      report = onMove
      return stop
    })
    const store = useStorageStore()
    await store.open()
    await store.choose('work')
    expect(store.moving).toBe(true)
    report({ ...moving.move, percent: 60 })
    expect(store.folders?.move.percent).toBe(60)
    report({ status: 'done', percent: 100, target: 'E:\\Work', error: null })
    expect(storage.fetchFolders).toHaveBeenCalledTimes(2)
    store.close()
  })

  it('stops listening when the panel closes', async () => {
    vi.spyOn(storage, 'fetchFolders').mockResolvedValue(moving)
    const stop = vi.fn()
    vi.spyOn(storage, 'followMove').mockReturnValue(stop)
    const store = useStorageStore()
    await store.open()
    store.close()
    expect(stop).toHaveBeenCalledOnce()
  })

  it('explains a refused change and a failed move', async () => {
    vi.spyOn(storage, 'pickFolder').mockResolvedValue('E:\\Work')
    vi.spyOn(storage, 'moveWorkFolder').mockRejectedValue(new ApiError(409, 'b', 'busy'))
    const store = useStorageStore()
    await store.choose('work')
    expect(store.foldersError).toBe('busy')
    vi.spyOn(storage, 'fetchFolders').mockResolvedValue({
      ...sampleFolders,
      move: { status: 'failed', percent: 0, target: 'E:\\Work', error: 'move_failed' },
    })
    await store.open()
    expect(store.foldersError).toBe('move_failed')
  })

  it('asks about the card again while it is being checked', async () => {
    vi.useFakeTimers()
    const checking: storage.GraphicsData = {
      ...sampleGraphics,
      export: { available: false, reason: 'checking' },
    }
    const fetch = vi
      .spyOn(storage, 'fetchGraphics')
      .mockResolvedValueOnce(checking)
      .mockResolvedValue(sampleGraphics)
    const store = useStorageStore()
    await store.open()
    await vi.advanceTimersByTimeAsync(2000)
    expect(fetch).toHaveBeenCalledTimes(2)
    expect(store.graphics?.export.available).toBe(true)
    await vi.advanceTimersByTimeAsync(5000)
    expect(fetch).toHaveBeenCalledTimes(2)
  })

  it('saves the switch', async () => {
    const save = vi
      .spyOn(storage, 'saveGraphics')
      .mockResolvedValue({ ...sampleGraphics, enabled: false })
    const store = useStorageStore()
    await store.setUseGpu(false)
    expect(save).toHaveBeenCalledWith(false)
    expect(store.graphics?.enabled).toBe(false)
  })
})
