import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { ApiError, BACKEND_UNREACHABLE } from '@/core/api/client'
import {
  cancelJob,
  fetchJob,
  fetchLatestJob,
  followJob,
  parseSpaceShortage,
  startJob,
  type JobData,
  type JobProgress,
  type SpaceShortage,
} from '@/core/api/jobClient'
import { useClipSettingsStore } from '@/features/clip-settings/clipSettingsStore'

/** Reasons a job could not be started that the screen has a friendly text for. */
export const START_ERROR_CODES = [
  'no_source',
  'no_settings',
  'job_running',
  'not_enough_space',
  'unknown',
  BACKEND_UNREACHABLE,
] as const

/** Union of the start error codes. */
export type StartErrorCode = (typeof START_ERROR_CODES)[number]

/** Turns anything thrown while starting into a known code. */
function toStartErrorCode(error: unknown): StartErrorCode {
  const code = error instanceof ApiError ? error.code : null
  return START_ERROR_CODES.find((known) => known === code) ?? 'unknown'
}

/**
 * Single source of truth for the current job. The backend's job table is the truth; this store
 * mirrors it: it follows the live stream for the numbers and re-reads the whole job whenever the
 * clip changes or the job ends, so clip states are never guessed in the browser.
 */
export const useJobStore = defineStore('job', () => {
  const job = ref<JobData | null>(null)
  const loading = ref(false)
  const starting = ref(false)
  const startError = ref<StartErrorCode | null>(null)
  /** Free and needed bytes when the disk is too small. */
  const shortage = ref<SpaceShortage | null>(null)
  const loadFailed = ref(false)

  let stopFollowing: (() => void) | null = null

  const isActive = computed(
    () => job.value !== null && (job.value.status === 'queued' || job.value.status === 'running'),
  )
  const finishedCount = computed(
    () => job.value?.clips.filter((clip) => clip.status === 'done').length ?? 0,
  )

  /** Stops listening to the live stream. */
  function unfollow(): void {
    stopFollowing?.()
    stopFollowing = null
  }

  /** Re-reads the job from the backend (the truth) and keeps following it while it is active. */
  async function refresh(): Promise<void> {
    if (!job.value) return
    try {
      job.value = await fetchJob(job.value.id)
      loadFailed.value = false
    } catch {
      loadFailed.value = true
      return
    }
    if (!isActive.value) unfollow()
  }

  /** Applies one live update; a new clip or a final state triggers a full re-read. */
  function onProgress(progress: JobProgress): void {
    const current = job.value
    if (!current || current.id !== progress.jobId) return
    const clipChanged = progress.clipIndex !== current.progress.clipIndex
    const statusChanged = progress.status !== current.status
    job.value = { ...current, status: progress.status, step: progress.step, progress }
    if (clipChanged || statusChanged) void refresh()
  }

  /** Listens to the live stream of the current job. */
  function follow(): void {
    unfollow()
    if (!job.value || !isActive.value) return
    stopFollowing = followJob(job.value.id, onProgress, () => void refresh())
  }

  /** Reads the latest job so the Results screen survives a page reload. */
  async function loadLatest(): Promise<void> {
    loading.value = true
    try {
      job.value = await fetchLatestJob()
      loadFailed.value = false
    } catch {
      loadFailed.value = true
    } finally {
      loading.value = false
    }
    follow()
  }

  /**
   * Saves the clip settings, then asks the backend to start making the clips.
   * @returns true when the job started; false when it was refused (see `startError`).
   */
  async function start(): Promise<boolean> {
    starting.value = true
    startError.value = null
    shortage.value = null
    try {
      await useClipSettingsStore().saveNow()
      job.value = await startJob()
      follow()
      return true
    } catch (caught) {
      startError.value = toStartErrorCode(caught)
      if (startError.value === 'not_enough_space' && caught instanceof ApiError) {
        shortage.value = parseSpaceShortage(caught.detail)
      }
      return false
    } finally {
      starting.value = false
    }
  }

  /** Stops the running job. */
  async function cancel(): Promise<void> {
    if (!job.value) return
    try {
      job.value = await cancelJob(job.value.id)
      unfollow()
    } catch {
      loadFailed.value = true
    }
  }

  return {
    job,
    loading,
    starting,
    startError,
    shortage,
    loadFailed,
    isActive,
    finishedCount,
    loadLatest,
    start,
    cancel,
    unfollow,
  }
})
