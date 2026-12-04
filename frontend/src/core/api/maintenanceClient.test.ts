import { afterEach, describe, expect, it, vi } from 'vitest'
import { clearTemporaryFiles, fetchTemporaryFiles } from './maintenanceClient'

/** Makes `fetch` answer once with `body` and returns the spy. */
function answer(body: unknown) {
  const spy = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 200 }))
  vi.stubGlobal('fetch', spy)
  return spy
}

afterEach(() => vi.unstubAllGlobals())

describe('maintenanceClient', () => {
  it('reads the sizes', async () => {
    answer({ temporary_bytes: 20, kept_bytes: 7 })
    expect(await fetchTemporaryFiles()).toEqual({ temporaryBytes: 20, keptBytes: 7 })
  })

  it('asks to delete, with or without kept downloads', async () => {
    const spy = answer({ freed_bytes: 27, temporary_bytes: 0, kept_bytes: 0 })
    expect(await clearTemporaryFiles(true)).toEqual({
      freedBytes: 27,
      temporaryBytes: 0,
      keptBytes: 0,
    })
    expect(spy.mock.calls[0][0]).toBe('/api/temporary-files/clear')
    expect(spy.mock.calls[0][1].body).toBe('{"include_kept":true}')
  })
})
