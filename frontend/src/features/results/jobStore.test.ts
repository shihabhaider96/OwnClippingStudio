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
      status: status === 'done' ? ('done' as const) : ('queued' as const),
      step: null,
      progress: 0,
      outputPath: null,
      error: null,
    })),
  }
}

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
})
