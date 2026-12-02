import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as client from '@/core/api/client'
import { useHealthStore } from './healthStore'

describe('healthStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it('becomes connected and lists missing tools', async () => {
    vi.spyOn(client, 'fetchHealth').mockResolvedValue({
      status: 'ok',
      tools: {
        ffmpeg: { available: true, version: '7.1', path: 'C:/ffmpeg.exe' },
        'yt-dlp': { available: false, version: null, path: null },
      },
    })
    const store = useHealthStore()
    await store.refresh()
    expect(store.state).toBe('connected')
    expect(store.missingTools).toEqual(['yt-dlp'])
  })

  it('becomes unreachable when the request fails', async () => {
    vi.spyOn(client, 'fetchHealth').mockRejectedValue(new Error('offline'))
    const store = useHealthStore()
    await store.refresh()
    expect(store.state).toBe('unreachable')
    expect(store.health).toBeNull()
  })
})
