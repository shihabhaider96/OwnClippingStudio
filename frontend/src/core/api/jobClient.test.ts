import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  cancelJob,
  clipFileUrl,
  clipThumbnailUrl,
  deleteClip,
  fetchAppSettings,
  fetchStorage,
  openFolder,
  retryClips,
  fetchLatestJob,
  followJob,
  parseSpaceShortage,
  saveAppSettings,
  startJob,
} from './jobClient'

/** Replaces fetch with a canned answer. */
function stubFetch(status: number, body: unknown): ReturnType<typeof vi.fn> {
  const mock = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }))
  vi.stubGlobal('fetch', mock)
  return mock
}

const progressDto = {
  job_id: 'j1',
  status: 'running',
  step: 'creating',
  clip_index: 2,
  clip_count: 3,
  percent: 55.5,
  step_percent: 0.4,
}

const jobDto = {
  id: 'j1',
  title: 'Talk',
  status: 'running',
  step: 'creating',
  error: null,
  download_mode: 'sections',
  keep_downloads: false,
  output_dir: 'C:\\Videos\\OwnClipping',
  created_at: '2026-12-04T09:20:00+00:00',
  progress: progressDto,
  clips: [
    {
      position: 1,
      start: 0,
      end: 30,
      status: 'done',
      step: null,
      progress: 1,
      output_path: 'C:\\Videos\\OwnClipping\\Talk_clip1.mp4',
      error: null,
      size_bytes: 1234,
      file_missing: false,
    },
  ],
}

describe('jobClient', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('starts a job and converts the answer', async () => {
    const mock = stubFetch(201, jobDto)
    const job = await startJob('s1')
    expect(mock).toHaveBeenCalledWith(
      '/api/jobs',
      expect.objectContaining({ method: 'POST', body: '{"source_id":"s1"}' }),
    )
    expect(job.createdAt).toBe('2026-12-04T09:20:00+00:00')
    expect(job.downloadMode).toBe('sections')
    expect(job.progress).toEqual({
      jobId: 'j1',
      status: 'running',
      step: 'creating',
      clipIndex: 2,
      clipCount: 3,
      percent: 55.5,
      stepFraction: 0.4,
    })
    expect(job.clips[0].outputPath).toBe('C:\\Videos\\OwnClipping\\Talk_clip1.mp4')
  })

  it('reads the latest job, or null', async () => {
    stubFetch(200, { job: null })
    expect(await fetchLatestJob()).toBeNull()
    stubFetch(200, { job: jobDto })
    expect((await fetchLatestJob())?.id).toBe('j1')
  })

  it('cancels a job', async () => {
    const mock = stubFetch(200, { ...jobDto, status: 'cancelled' })
    expect((await cancelJob('j1')).status).toBe('cancelled')
    expect(mock.mock.calls[0][0]).toBe('/api/jobs/j1/cancel')
  })

  it('reads and saves the app settings', async () => {
    stubFetch(200, { keep_downloads: true })
    expect(await fetchAppSettings()).toEqual({ keepDownloads: true })
    const mock = stubFetch(200, { keep_downloads: true })
    await saveAppSettings({ keepDownloads: true })
    expect(JSON.parse(mock.mock.calls[0][1].body as string)).toEqual({ keep_downloads: true })
  })

  it('converts the size and the missing flag of a clip', async () => {
    stubFetch(200, { job: jobDto })
    const clip = (await fetchLatestJob())?.clips[0]
    expect(clip?.sizeBytes).toBe(1234)
    expect(clip?.fileMissing).toBe(false)
  })

  it('deletes and retries clips with the right requests', async () => {
    let mock = stubFetch(200, jobDto)
    await deleteClip('j1', 2)
    expect(mock).toHaveBeenCalledWith(
      '/api/jobs/j1/clips/2',
      expect.objectContaining({ method: 'DELETE' }),
    )
    mock = stubFetch(200, jobDto)
    await retryClips('j1', 2)
    expect(mock.mock.calls[0][0]).toBe('/api/jobs/j1/clips/2/retry')
    mock = stubFetch(200, jobDto)
    await retryClips('j1')
    expect(mock.mock.calls[0][0]).toBe('/api/jobs/j1/retry')
  })

  it('opens the folder, optionally highlighting a clip', async () => {
    let mock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', mock)
    await openFolder('j1')
    expect(mock.mock.calls[0][0]).toBe('/api/jobs/j1/open-folder')
    mock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', mock)
    await openFolder('j1', 3)
    expect(mock.mock.calls[0][0]).toBe('/api/jobs/j1/open-folder?position=3')
  })

  it('reads the storage numbers', async () => {
    stubFetch(200, { free_bytes: 10, today_bytes: 4, today_clips: 2, output_dir: 'D:/out' })
    expect(await fetchStorage()).toEqual({
      freeBytes: 10,
      todayBytes: 4,
      todayClips: 2,
      outputDir: 'D:/out',
    })
  })

  it('builds the addresses of a clip file and its picture', () => {
    expect(clipFileUrl('j1', 2)).toBe('/api/jobs/j1/clips/2/file')
    expect(clipFileUrl('j1', 2, true)).toBe('/api/jobs/j1/clips/2/file?download=true')
    expect(clipThumbnailUrl('j1', 2)).toBe('/api/jobs/j1/clips/2/thumbnail')
  })

  it('parses the disk shortage detail', () => {
    expect(parseSpaceShortage('needed=300;free=100')).toEqual({ needed: 300, free: 100 })
    expect(parseSpaceShortage('something else')).toBeNull()
    expect(parseSpaceShortage('')).toBeNull()
  })

  describe('followJob', () => {
    /** A stand-in for EventSource that the test can feed. */
    class FakeEventSource {
      static last: FakeEventSource
      onmessage: ((message: MessageEvent<string>) => void) | null = null
      onerror: (() => void) | null = null
      closed = false
      constructor(readonly url: string) {
        FakeEventSource.last = this
      }
      close(): void {
        this.closed = true
      }
    }

    it('delivers converted updates and closes when the job ends', () => {
      vi.stubGlobal('EventSource', FakeEventSource)
      const seen: number[] = []
      followJob('j1', (progress) => seen.push(progress.percent), vi.fn())
      const source = FakeEventSource.last
      expect(source.url).toBe('/api/jobs/j1/events')
      source.onmessage?.({ data: JSON.stringify(progressDto) } as MessageEvent<string>)
      expect(seen).toEqual([55.5])
      expect(source.closed).toBe(false)
      source.onmessage?.({
        data: JSON.stringify({ ...progressDto, status: 'done', percent: 100 }),
      } as MessageEvent<string>)
      expect(source.closed).toBe(true)
    })

    it('reports a broken connection and can be closed by the caller', () => {
      vi.stubGlobal('EventSource', FakeEventSource)
      const lost = vi.fn()
      const stop = followJob('j1', vi.fn(), lost)
      FakeEventSource.last.onerror?.()
      expect(lost).toHaveBeenCalledOnce()
      stop()
      expect(FakeEventSource.last.closed).toBe(true)
    })
  })
})
