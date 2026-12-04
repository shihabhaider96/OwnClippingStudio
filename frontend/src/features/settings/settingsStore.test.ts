import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as client from '@/core/api/client'
import * as maintenance from '@/core/api/maintenanceClient'
import * as sourceClient from '@/core/api/sourceClient'
import { useSettingsStore } from './settingsStore'

beforeEach(() => {
  setActivePinia(createPinia())
  vi.restoreAllMocks()
  vi.spyOn(client, 'fetchHealth').mockResolvedValue({ status: 'ok', tools: {} })
  vi.spyOn(maintenance, 'fetchTemporaryFiles').mockResolvedValue({
    temporaryBytes: 20,
    keptBytes: 7,
  })
})

describe('settingsStore', () => {
  it('reads the sizes when the panel opens', async () => {
    const store = useSettingsStore()
    await store.open()
    expect(store.files).toEqual({ temporaryBytes: 20, keptBytes: 7 })
  })

  it('shows how much a clean-up freed', async () => {
    const clear = vi
      .spyOn(maintenance, 'clearTemporaryFiles')
      .mockResolvedValue({ freedBytes: 27, temporaryBytes: 0, keptBytes: 0 })
    const store = useSettingsStore()
    await store.open()
    store.includeKept = true
    await store.clear()
    expect(clear).toHaveBeenCalledWith(true)
    expect(store.freedBytes).toBe(27)
    expect(store.includeKept).toBe(false)
  })

  it('says that nothing can be changed while clips are made', async () => {
    vi.spyOn(maintenance, 'clearTemporaryFiles').mockRejectedValue(
      new client.ApiError(409, 'busy', 'busy'),
    )
    vi.spyOn(sourceClient, 'updateYtDlp').mockRejectedValue(new client.ApiError(409, 'b', 'busy'))
    const store = useSettingsStore()
    await store.clear()
    await store.update()
    expect([store.filesError, store.updateError]).toEqual(['busy', 'busy'])
    expect([store.clearing, store.updating]).toEqual([false, false])
  })

  it('reports the new yt-dlp version', async () => {
    vi.spyOn(sourceClient, 'updateYtDlp').mockResolvedValue('2099.01.01')
    const store = useSettingsStore()
    await store.update()
    expect(store.updatedVersion).toBe('2099.01.01')
  })
})
