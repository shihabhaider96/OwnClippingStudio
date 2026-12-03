import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  cancelJob,
  fetchAppSettings,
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
    },
  ],
}

describe('jobClient', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('starts a job and converts the answer', async () => {
    const mock = stubFetch(201, jobDto)
    const job = await startJob()
    expect(mock).toHaveBeenCalledWith('/api/jobs', expect.objectContaining({ method: 'POST' }))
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
