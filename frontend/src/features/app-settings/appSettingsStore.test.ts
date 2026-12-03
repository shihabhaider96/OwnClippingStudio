import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as client from '@/core/api/jobClient'
import { useAppSettingsStore } from './appSettingsStore'

describe('appSettingsStore', () => {
  beforeEach(() => setActivePinia(createPinia()))
  afterEach(() => vi.restoreAllMocks())

  it('loads the saved value', async () => {
    vi.spyOn(client, 'fetchAppSettings').mockResolvedValue({ keepDownloads: true })
    const store = useAppSettingsStore()
    await store.load()
    expect(store.keepDownloads).toBe(true)
    expect(store.failed).toBe(false)
  })

  it('saves a change', async () => {
    const save = vi.spyOn(client, 'saveAppSettings').mockResolvedValue({ keepDownloads: true })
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
})
