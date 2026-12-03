import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, BACKEND_UNREACHABLE } from './client'
import { fetchCurrentSource, localFileUrl, pickLocalFile, readLink } from './sourceClient'

/** Replaces fetch with a canned answer. */
function stubFetch(status: number, body: unknown): ReturnType<typeof vi.fn> {
  const mock = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }))
  vi.stubGlobal('fetch', mock)
  return mock
}

const dto = {
  id: 'a1',
  kind: 'link',
  title: 'Talk',
  channel: 'Chan',
  duration_seconds: 14400,
  thumbnail_url: 'https://img/x.jpg',
  live_status: 'was_live',
  is_clippable: true,
  url: 'https://a.com/v',
  youtube_video_id: null,
  extractor: 'Generic',
  available_heights: [1080],
  width: 1920,
  height: 1080,
  is_vertical: false,
  file_name: null,
  file_size_bytes: null,
  folder: null,
  file_path: null,
}

describe('sourceClient', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('posts the link and converts the answer to camelCase', async () => {
    const mock = stubFetch(200, dto)
    const source = await readLink('https://a.com/v')
    expect(mock).toHaveBeenCalledWith(
      '/api/source/link',
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ url: 'https://a.com/v' }) }),
    )
    expect(source).toMatchObject({
      durationSeconds: 14400,
      liveStatus: 'was_live',
      isClippable: true,
      availableHeights: [1080],
      width: 1920,
      height: 1080,
      isVertical: false,
      fileName: null,
      fileSizeBytes: null,
      folder: null,
      filePath: null,
    })
  })

  it('converts the file details of a local file', async () => {
    stubFetch(200, {
      source: {
        ...dto,
        kind: 'file',
        thumbnail_url: '/api/source/file/thumbnail?v=a1',
        file_name: 'holiday.mp4',
        file_size_bytes: 123456,
        folder: 'D:\\Videos',
        file_path: 'D:\\Videos\\holiday.mp4',
      },
    })
    expect(await pickLocalFile()).toMatchObject({
      thumbnailUrl: '/api/source/file/thumbnail?v=a1',
      fileName: 'holiday.mp4',
      fileSizeBytes: 123456,
      folder: 'D:\\Videos',
      filePath: 'D:\\Videos\\holiday.mp4',
    })
  })

  it('maps a missing source to null', async () => {
    stubFetch(200, { source: null })
    expect(await fetchCurrentSource()).toBeNull()
    stubFetch(200, { source: null })
    expect(await pickLocalFile()).toBeNull()
  })

  it('keeps the backend error code and detail', async () => {
    stubFetch(403, { error: { code: 'login_required', detail: 'Sign in' } })
    const error = await readLink('https://a.com/v').catch((caught: unknown) => caught)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 403, code: 'login_required', detail: 'Sign in' })
  })

  it('reports an unreachable backend with its own code', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(readLink('https://a.com/v')).rejects.toMatchObject({ code: BACKEND_UNREACHABLE })
  })

  it('builds the local file url with the id as cache buster', () => {
    expect(localFileUrl('a b')).toBe('/api/source/file?v=a%20b')
  })
})
