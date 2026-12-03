import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  fetchClipSettings,
  previewFrameUrl,
  saveClipSettings,
  type ClipSettingsData,
} from './clipSettingsClient'

/** Replaces fetch with a canned answer. */
function stubFetch(status: number, body: unknown): ReturnType<typeof vi.fn> {
  const mock = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }))
  vi.stubGlobal('fetch', mock)
  return mock
}

const data: ClipSettingsData = {
  sourceId: 'a1',
  splitMode: 'manual',
  lengthSeconds: 30,
  clipCount: 5,
  startFrom: 0,
  manualClips: [{ start: 1, end: 9 }],
  outputMode: 'center_crop',
  cropPosition: 20,
}

const dto = {
  source_id: 'a1',
  split_mode: 'manual',
  length_seconds: 30,
  clip_count: 5,
  start_from: 0,
  manual_clips: [{ start: 1, end: 9 }],
  output_mode: 'center_crop',
  crop_position: 20,
}

describe('clipSettingsClient', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('converts saved settings to camelCase and null to null', async () => {
    stubFetch(200, { settings: dto })
    expect(await fetchClipSettings()).toEqual(data)
    stubFetch(200, { settings: null })
    expect(await fetchClipSettings()).toBeNull()
  })

  it('sends snake_case when saving', async () => {
    const mock = stubFetch(200, dto)
    expect(await saveClipSettings(data)).toEqual(data)
    expect(mock.mock.calls[0][0]).toBe('/api/clip-settings')
    expect(mock.mock.calls[0][1].method).toBe('PUT')
    expect(JSON.parse(mock.mock.calls[0][1].body)).toEqual(dto)
  })

  it('surfaces the backend error code', async () => {
    stubFetch(422, { error: { code: 'bad_count', detail: '9' } })
    await expect(saveClipSettings(data)).rejects.toMatchObject({ code: 'bad_count' })
  })

  it('builds the preview address', () => {
    expect(previewFrameUrl(12, 'fit_blur', 50)).toBe(
      '/api/preview/frame?seconds=12&mode=fit_blur&position=50',
    )
  })
})
