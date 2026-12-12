import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as client from '@/core/api/jobClient'
import { useAppSettingsStore } from './appSettingsStore'

describe('appSettingsStore', () => {
  beforeEach(() => setActivePinia(createPinia()))
  afterEach(() => vi.restoreAllMocks())

  it('loads the saved value', async () => {
    vi.spyOn(client, 'fetchAppSettings').mockResolvedValue({
      keepDownloads: true,
      myLanguage: 'auto',
      hideBadWords: true,
    })
    const store = useAppSettingsStore()
    await store.load()
    expect(store.keepDownloads).toBe(true)
    expect(store.failed).toBe(false)
  })

  it('saves a change', async () => {
    const save = vi
      .spyOn(client, 'saveAppSettings')
      .mockResolvedValue({ keepDownloads: true, myLanguage: 'auto', hideBadWords: true })
    const store = useAppSettingsStore()
    await store.setKeepDownloads(true)
    expect(save).toHaveBeenCalledWith({ keepDownloads: true })
    expect(store.keepDownloads).toBe(true)
    expect(store.saving).toBe(false)
  })

  it('puts the old value back when saving fails', async () => {
    vi.spyOn(client, 'saveAppSettings').mockRejectedValue(new Error('down'))
    const store = useAppSettingsStore()
    await store.setKeepDownloads(true)
    expect(store.keepDownloads).toBe(false)
    expect(store.failed).toBe(true)
  })

  it('keeps the defaults when loading fails', async () => {
    vi.spyOn(client, 'fetchAppSettings').mockRejectedValue(new Error('down'))
    const store = useAppSettingsStore()
    await store.load()
    expect(store.keepDownloads).toBe(false)
    expect(store.failed).toBe(true)
  })

  it('saves the language and the bad word switch one by one', async () => {
    const save = vi
      .spyOn(client, 'saveAppSettings')
      .mockResolvedValueOnce({ keepDownloads: false, myLanguage: 'ur', hideBadWords: true })
      .mockResolvedValueOnce({ keepDownloads: false, myLanguage: 'ur', hideBadWords: false })
    const store = useAppSettingsStore()
    await store.setMyLanguage('ur')
    await store.setHideBadWords(false)
    expect(save).toHaveBeenNthCalledWith(1, { myLanguage: 'ur' })
    expect(save).toHaveBeenNthCalledWith(2, { hideBadWords: false })
    expect([store.myLanguage, store.hideBadWords]).toEqual(['ur', false])
  })

  it('puts the old language back when saving fails', async () => {
    vi.spyOn(client, 'saveAppSettings').mockRejectedValue(new Error('down'))
    const store = useAppSettingsStore()
    await store.setMyLanguage('hi')
    expect(store.myLanguage).toBe('auto')
    expect(store.failed).toBe(true)
  })
})
