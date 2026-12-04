import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { ApiError, BACKEND_UNREACHABLE } from '@/core/api/client'
import {
  cancelJob,
  deleteClip,
  fetchJob,
  fetchJobHistory,
  fetchLatestJob,
  fetchStorage,
  followJob,
  openFolder,
  parseSpaceShortage,
  retryClips,
  startJob,
  type JobClip,
  type JobData,
  type JobProgress,
  type SpaceShortage,
  type StorageData,
} from '@/core/api/jobClient'
import { useClipSettingsStore } from '@/features/clip-settings/clipSettingsStore'
import { useSourceStore } from '@/features/source/sourceStore'

/** Reasons a job could not be started that the screen has a friendly text for. */
export const START_ERROR_CODES = [
  'no_source',
  'no_settings',
  'job_running',
  'captions_running',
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

/** Reasons a clip action (delete, retry, open folder) failed that the screen has a text for. */
export const ACTION_ERROR_CODES = [
  'job_running',
  'nothing_to_retry',
  'clip_not_ready',
  'clip_not_found',
  'job_not_found',
  'unknown',
  BACKEND_UNREACHABLE,
] as const

/** Union of the action error codes. */
export type ActionErrorCode = (typeof ACTION_ERROR_CODES)[number]

/** Turns anything thrown by a clip action into a known code. */
function toActionErrorCode(error: unknown): ActionErrorCode {
  const code = error instanceof ApiError ? error.code : null
  return ACTION_ERROR_CODES.find((known) => known === code) ?? 'unknown'
}

/**
 * Single source of truth for the shown job and the job history. The backend's job table is the truth; this store
 * mirrors it: it follows the live stream for the numbers and re-reads the whole job whenever the
 * clip changes or the job ends, so clip states are never guessed in the browser.
 */
export const useJobStore = defineStore('job', () => {
  const job = ref<JobData | null>(null)
  /** The newest jobs first. */
  const history = ref<JobData[]>([])
  const loading = ref(false)
  const starting = ref(false)
  const startError = ref<StartErrorCode | null>(null)
  /** Free and needed bytes when the disk is too small. */
  const shortage = ref<SpaceShortage | null>(null)
  const loadFailed = ref(false)
  /** Free disk space and the size of today's clips. */
  const storage = ref<StorageData | null>(null)
  /** Why the last clip action failed; cleared when the next one starts. */
  const actionError = ref<ActionErrorCode | null>(null)

  let stopFollowing: (() => void) | null = null

  const isActive = computed(
    () => job.value !== null && (job.value.status === 'queued' || job.value.status === 'running'),
  )
  const finishedCount = computed(
    () => job.value?.clips.filter((clip) => clip.status === 'done').length ?? 0,
  )
  /** Clips that are made and still on the PC (the grid). */
  const readyClips = computed<JobClip[]>(
    () => job.value?.clips.filter((clip) => clip.status === 'done') ?? [],
  )
  /** Clips that failed and can be tried again. */
  const failedClips = computed<JobClip[]>(
    () => job.value?.clips.filter((clip) => clip.status === 'failed') ?? [],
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
    if (!isActive.value) {
      unfollow()
      await Promise.all([loadStorage(), loadHistory()])
    }
  }

  /** Reads the job history; the list from before stays when this fails. */
  async function loadHistory(): Promise<void> {
    try {
      history.value = await fetchJobHistory()
    } catch (caught) {
      console.warn('Job history not read', caught)
    }
  }

  /** Shows the clips of a job from the history. */
  async function openJob(id: string): Promise<void> {
    unfollow()
    actionError.value = null
    try {
      job.value = await fetchJob(id)
      loadFailed.value = false
    } catch (caught) {
      actionError.value = toActionErrorCode(caught)
    }
    follow()
  }

  /**
   * Catches up after the person comes back to the tab: another tab may have started, cancelled
   * or deleted something. Whoever watched the newest job sees the newest job.
   */
  async function sync(): Promise<void> {
    const watchedNewest = job.value === null || job.value.id === history.value[0]?.id
    await loadHistory()
    const newest = history.value[0]
    if (watchedNewest && newest) job.value = newest
    else await refresh()
    follow()
    await loadStorage()
  }

  /** Reads free space and today's clip size; the note simply stays hidden when this fails. */
  async function loadStorage(): Promise<void> {
    try {
      storage.value = await fetchStorage()
    } catch {
      storage.value = null
    }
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
    await Promise.all([loadStorage(), loadHistory()])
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
      job.value = await startJob(useSourceStore().source?.id ?? null)
      follow()
      void loadHistory()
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

  /**
   * Runs one clip action against the backend and keeps the job it answers with.
   * @returns true when it worked; false when it failed (see `actionError`).
   */
  async function act(action: (current: JobData) => Promise<JobData | void>): Promise<boolean> {
    const current = job.value
    if (!current) return false
    actionError.value = null
    try {
      const updated = await action(current)
      if (updated) job.value = updated
      return true
    } catch (caught) {
      actionError.value = toActionErrorCode(caught)
      return false
    }
  }

  /** Deletes a finished clip's file after the person confirmed. */
  async function removeClip(position: number): Promise<boolean> {
    const worked = await act((current) => deleteClip(current.id, position))
    if (worked) await loadStorage()
    return worked
  }

  /** Makes failed clips again: one clip, or every failed clip when `position` is omitted. */
  async function retry(position?: number): Promise<boolean> {
    const worked = await act((current) => retryClips(current.id, position))
    if (worked) follow()
    return worked
  }

  /** Shows the output folder in Explorer, with one clip highlighted when `position` is given. */
  function showFolder(position?: number): Promise<boolean> {
    return act((current) => openFolder(current.id, position))
  }

  return {
    history,
    loadHistory,
    openJob,
    sync,
    storage,
    actionError,
    readyClips,
    failedClips,
    loadStorage,
    removeClip,
    retry,
    showFolder,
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
