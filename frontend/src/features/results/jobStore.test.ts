import { flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/core/api/client'
import * as client from '@/core/api/jobClient'
import { useJobStore } from './jobStore'

/** A job in the given state with two clips. */
function makeJob(status: client.JobStatus, clipIndex: number | null = null): client.JobData {
  return {
    id: 'j1',
    title: 'Talk',
    status,
    step: null,
    error: null,
    downloadMode: 'sections',
    keepDownloads: false,
    outputDir: 'C:\\Videos\\OwnClipping',
    createdAt: '2026-12-04T09:20:00+00:00',
    progress: {
      jobId: 'j1',
      status,
      step: null,
      clipIndex,
      clipCount: 2,
      percent: status === 'done' ? 100 : 0,
      stepFraction: null,
    },
    clips: [1, 2].map((position) => ({
      position,
      start: 0,
      end: 30,
      lengthSeconds: 30,
      status: status === 'done' ? ('done' as const) : ('queued' as const),
      step: null,
      progress: 0,
      outputPath: null,
      error: null,
      sizeBytes: null,
      fileMissing: false,
    })),
  }
}

/** An older job of the history. */
const older: client.JobData = { ...makeJob('done'), id: 'j0' }

describe('jobStore history', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.spyOn(client, 'fetchStorage').mockRejectedValue(new Error('not needed here'))
  })
  afterEach(() => vi.restoreAllMocks())

  it('opens an older job from the history', async () => {
    vi.spyOn(client, 'fetchJob').mockResolvedValue(older)
    const store = useJobStore()
    await store.openJob('j0')
    expect(store.job?.id).toBe('j0')
  })

  it('shows a job another tab started to whoever watched the newest one', async () => {
    const newer = { ...makeJob('done'), id: 'j2' }
    const history = vi.spyOn(client, 'fetchJobHistory').mockResolvedValue([makeJob('done')])
    vi.spyOn(client, 'fetchLatestJob').mockResolvedValue(makeJob('done'))
    const store = useJobStore()
    await store.loadLatest()
    history.mockResolvedValue([newer, makeJob('done')])
    await store.sync()
    expect(store.job?.id).toBe('j2')
  })

  it('keeps an older job on the screen when the person chose it', async () => {
    vi.spyOn(client, 'fetchJobHistory').mockResolvedValue([makeJob('done'), older])
    vi.spyOn(client, 'fetchJob').mockResolvedValue(older)
    const store = useJobStore()
    await store.loadHistory()
    await store.openJob('j0')
    await store.sync()
    expect(store.job?.id).toBe('j0')
  })
})

describe('jobStore', () => {
  let push: (progress: client.JobProgress) => void
  let closed: boolean

  beforeEach(() => {
    setActivePinia(createPinia())
    closed = false
    vi.spyOn(client, 'followJob').mockImplementation((_id, onProgress) => {
      push = onProgress
      return () => {
        closed = true
      }
    })
  })
  afterEach(() => vi.restoreAllMocks())

  it('starts a job, follows it and re-reads it when the clip changes and when it ends', async () => {
    vi.spyOn(client, 'startJob').mockResolvedValue(makeJob('queued'))
    const read = vi.spyOn(client, 'fetchJob').mockResolvedValue(makeJob('running', 1))
    const store = useJobStore()
    expect(await store.start()).toBe(true)
    expect(store.isActive).toBe(true)

    push({ ...makeJob('running', 1).progress, percent: 10 })
    expect(store.job?.progress.percent).toBe(10)
    await flushPromises()
    expect(read).toHaveBeenCalledTimes(1) // status and clip changed once

    push({ ...makeJob('running', 1).progress, percent: 20 })
    expect(read).toHaveBeenCalledTimes(1) // same clip, same status: numbers only

    read.mockResolvedValue(makeJob('done'))
    push(makeJob('done').progress)
    await flushPromises()
    expect(store.job?.status).toBe('done')
    expect(store.finishedCount).toBe(2)
    expect(closed).toBe(true)
  })

  it('ignores updates of another job', async () => {
    vi.spyOn(client, 'startJob').mockResolvedValue(makeJob('queued'))
    const store = useJobStore()
    await store.start()
    push({ ...makeJob('running').progress, jobId: 'other', percent: 90 })
    expect(store.job?.progress.percent).toBe(0)
  })

  it('reports a refusal with the disk numbers', async () => {
    vi.spyOn(client, 'startJob').mockRejectedValue(
      new ApiError(507, 'x', 'not_enough_space', 'needed=300;free=100'),
    )
    const store = useJobStore()
    expect(await store.start()).toBe(false)
    expect(store.startError).toBe('not_enough_space')
    expect(store.shortage).toEqual({ needed: 300, free: 100 })
    expect(store.job).toBeNull()
  })

  it('maps unknown errors to "unknown"', async () => {
    vi.spyOn(client, 'startJob').mockRejectedValue(new Error('boom'))
    const store = useJobStore()
    await store.start()
    expect(store.startError).toBe('unknown')
  })

  it('loads the latest job after a reload and follows it only while active', async () => {
    const latest = vi.spyOn(client, 'fetchLatestJob').mockResolvedValue(makeJob('running', 1))
    const store = useJobStore()
    await store.loadLatest()
    expect(store.job?.status).toBe('running')
    expect(client.followJob).toHaveBeenCalledOnce()

    latest.mockResolvedValue(makeJob('done'))
    await store.loadLatest()
    expect(client.followJob).toHaveBeenCalledOnce()
  })

  it('cancels the job and stops listening', async () => {
    vi.spyOn(client, 'startJob').mockResolvedValue(makeJob('queued'))
    vi.spyOn(client, 'cancelJob').mockResolvedValue(makeJob('cancelled'))
    const store = useJobStore()
    await store.start()
    await store.cancel()
    expect(store.job?.status).toBe('cancelled')
    expect(store.isActive).toBe(false)
    expect(closed).toBe(true)
  })

  it('keeps the page usable when reading fails', async () => {
    vi.spyOn(client, 'fetchLatestJob').mockRejectedValue(new Error('down'))
    const store = useJobStore()
    await store.loadLatest()
    expect(store.loadFailed).toBe(true)
    expect(store.job).toBeNull()
  })

  describe('results actions', () => {
    const storage = { freeBytes: 100, todayBytes: 5, todayClips: 1, outputDir: 'D:/out' }

    it('reads the storage note with the latest job and again when the job ends', async () => {
      vi.spyOn(client, 'fetchLatestJob').mockResolvedValue(makeJob('running', 1))
      const read = vi.spyOn(client, 'fetchStorage').mockResolvedValue(storage)
      vi.spyOn(client, 'fetchJob').mockResolvedValue(makeJob('done'))
      const store = useJobStore()
      await store.loadLatest()
      expect(store.storage).toEqual(storage)
      push(makeJob('done').progress)
      await flushPromises()
      expect(read).toHaveBeenCalledTimes(2)
    })

    it('hides the storage note when it cannot be read', async () => {
      vi.spyOn(client, 'fetchStorage').mockRejectedValue(new Error('down'))
      const store = useJobStore()
      await store.loadStorage()
      expect(store.storage).toBeNull()
    })

    it('splits the clips into ready and failed ones', async () => {
      const job = makeJob('done')
      job.clips[0].status = 'done'
      job.clips[1].status = 'failed'
      vi.spyOn(client, 'fetchLatestJob').mockResolvedValue(job)
      vi.spyOn(client, 'fetchStorage').mockResolvedValue(storage)
      const store = useJobStore()
      await store.loadLatest()
      expect(store.readyClips.map((clip) => clip.position)).toEqual([1])
      expect(store.failedClips.map((clip) => clip.position)).toEqual([2])
    })

    it('deletes a clip, keeps the answer and refreshes the storage numbers', async () => {
      vi.spyOn(client, 'fetchLatestJob').mockResolvedValue(makeJob('done'))
      const read = vi.spyOn(client, 'fetchStorage').mockResolvedValue(storage)
      const remove = vi.spyOn(client, 'deleteClip').mockResolvedValue(makeJob('cancelled'))
      const store = useJobStore()
      await store.loadLatest()
      expect(await store.removeClip(2)).toBe(true)
      expect(remove).toHaveBeenCalledWith('j1', 2)
      expect(store.job?.status).toBe('cancelled')
      expect(read).toHaveBeenCalledTimes(2)
    })

    it('retries a clip and follows the job again', async () => {
      vi.spyOn(client, 'fetchLatestJob').mockResolvedValue(makeJob('done'))
      vi.spyOn(client, 'fetchStorage').mockResolvedValue(storage)
      const retry = vi.spyOn(client, 'retryClips').mockResolvedValue(makeJob('queued'))
      const store = useJobStore()
      await store.loadLatest()
      expect(client.followJob).not.toHaveBeenCalled()
      expect(await store.retry(2)).toBe(true)
      expect(retry).toHaveBeenCalledWith('j1', 2)
      expect(store.isActive).toBe(true)
      expect(client.followJob).toHaveBeenCalledOnce()
    })

    it('keeps the reason when an action fails and clears it on the next try', async () => {
      vi.spyOn(client, 'fetchLatestJob').mockResolvedValue(makeJob('done'))
      vi.spyOn(client, 'fetchStorage').mockResolvedValue(storage)
      const retry = vi
        .spyOn(client, 'retryClips')
        .mockRejectedValueOnce(new ApiError(409, 'x', 'job_running'))
        .mockResolvedValue(makeJob('queued'))
      const store = useJobStore()
      await store.loadLatest()
      expect(await store.retry()).toBe(false)
      expect(store.actionError).toBe('job_running')
      expect(await store.retry()).toBe(true)
      expect(store.actionError).toBeNull()
      expect(retry).toHaveBeenCalledTimes(2)
    })

    it('opens the folder, with and without a clip', async () => {
      vi.spyOn(client, 'fetchLatestJob').mockResolvedValue(makeJob('done'))
      vi.spyOn(client, 'fetchStorage').mockResolvedValue(storage)
      const open = vi.spyOn(client, 'openFolder').mockResolvedValue()
      const store = useJobStore()
      await store.loadLatest()
      await store.showFolder()
      await store.showFolder(2)
      expect(open.mock.calls).toEqual([
        ['j1', undefined],
        ['j1', 2],
      ])
    })

    it('does nothing without a job', async () => {
      const store = useJobStore()
      expect(await store.showFolder()).toBe(false)
      expect(await store.removeClip(1)).toBe(false)
    })
  })
})
