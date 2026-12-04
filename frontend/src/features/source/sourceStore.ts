import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { ApiError, BACKEND_UNREACHABLE } from '@/core/api/client'
import {
  clearCurrentSource,
  fetchCurrentSource,
  pickLocalFile,
  readLink,
  updateYtDlp,
  type SourceInfo,
} from '@/core/api/sourceClient'

/** Everything that can go wrong on this step; each code has a friendly text in `en.json`. */
export const SOURCE_ERROR_CODES = [
  'invalid_link',
  'unavailable',
  'login_required',
  'unsupported_site',
  'not_started',
  'no_internet',
  'ytdlp_outdated',
  'file_not_found',
  'not_a_video',
  'update_failed',
  'busy',
  'unknown',
  BACKEND_UNREACHABLE,
] as const

/** Union of the error codes. */
export type SourceErrorCode = (typeof SOURCE_ERROR_CODES)[number]

/** What the screen is doing right now. */
export type SourcePhase = 'idle' | 'reading' | 'picking' | 'ready' | 'error'

/** An error with its code and the raw technical message. */
export interface SourceError {
  code: SourceErrorCode
  detail: string
}

/** Turns anything thrown by the API client into a known error code (unknown ones become `unknown`). */
function toSourceError(error: unknown): SourceError {
  if (error instanceof ApiError) {
    const known = SOURCE_ERROR_CODES.find((code) => code === error.code)
    return { code: known ?? 'unknown', detail: error.detail || error.message }
  }
  return { code: 'unknown', detail: error instanceof Error ? error.message : String(error) }
}

/**
 * Single source of truth for the Source step: the link text, the chosen video and what is
 * happening. The backend session keeps the chosen video, so `restore()` brings it back after a
 * page reload.
 */
export const useSourceStore = defineStore('source', () => {
  const linkDraft = ref('')
  const source = ref<SourceInfo | null>(null)
  const phase = ref<SourcePhase>('idle')
  const error = ref<SourceError | null>(null)
  const updatingYtDlp = ref(false)
  const updatedVersion = ref<string | null>(null)
  /** Counts requests so a slow, older answer cannot overwrite a newer one. */
  let requestCounter = 0

  const isBusy = computed(() => phase.value === 'reading' || phase.value === 'picking')
  /** The next step is allowed only with a video that is ready for clipping. */
  /** True while the video is a stream that is live, not started or still processing. */
  const streamRunning = computed(() =>
    ['is_live', 'is_upcoming', 'post_live'].includes(source.value?.liveStatus ?? ''),
  )
  const canContinue = computed(() => source.value?.isClippable === true && !isBusy.value)

  /** Starts a request and returns its number. */
  function begin(next: SourcePhase): number {
    requestCounter += 1
    phase.value = next
    error.value = null
    updatedVersion.value = null
    return requestCounter
  }

  /** Records a failure of request `id` unless a newer request replaced it. */
  function fail(id: number, caught: unknown): void {
    if (id !== requestCounter) return
    error.value = toSourceError(caught)
    phase.value = 'error'
  }

  /** Stores the result of request `id` unless a newer request replaced it. */
  function succeed(id: number, result: SourceInfo | null): void {
    if (id !== requestCounter) return
    if (result) source.value = result
    phase.value = source.value ? 'ready' : 'idle'
  }

  /** Loads the source kept by the backend, for example after a page reload. */
  async function restore(): Promise<void> {
    const id = begin('reading')
    try {
      const restored = await fetchCurrentSource()
      // The link field shows the link of a link source and stays empty for a file.
      linkDraft.value = restored?.kind === 'link' ? (restored.url ?? '') : ''
      succeed(id, restored)
    } catch (caught) {
      fail(id, caught)
    }
  }

  /**
   * Takes over a video that was chosen or removed in another tab. Nothing is shown while it is
   * read, and nothing changes while this tab is busy itself or the video is still the same.
   */
  async function sync(): Promise<void> {
    if (isBusy.value) return
    const id = requestCounter
    let current: SourceInfo | null
    try {
      current = await fetchCurrentSource()
    } catch (caught) {
      console.warn('Video not read again', caught)
      return
    }
    if (id !== requestCounter || current?.id === source.value?.id) return
    source.value = current
    linkDraft.value = current?.kind === 'link' ? (current.url ?? '') : ''
    phase.value = current ? 'ready' : 'idle'
    error.value = null
  }

  /** Reads the metadata of a pasted link (nothing is downloaded). Empty text is ignored. */
  async function submitLink(text: string): Promise<void> {
    const trimmed = text.trim()
    if (!trimmed) return
    const id = begin('reading')
    // Only one source may look chosen: a file chosen before goes away as soon as a link is read
    // (card and preview), even if the link then fails. A link chosen before stays until replaced.
    if (source.value?.kind === 'file') source.value = null
    try {
      succeed(id, await readLink(trimmed))
    } catch (caught) {
      fail(id, caught)
    }
  }

  /** Opens the file dialog on this PC and uses the chosen video; cancelling changes nothing. */
  async function pickFile(): Promise<void> {
    const id = begin('picking')
    try {
      const picked = await pickLocalFile()
      // A chosen file replaces the link, so the link field is emptied (cancelling changes nothing).
      if (picked) linkDraft.value = ''
      succeed(id, picked)
    } catch (caught) {
      fail(id, caught)
    }
  }

  /** Forgets the chosen video so another one can be picked. */
  async function clear(): Promise<void> {
    try {
      await clearCurrentSource()
      source.value = null
      linkDraft.value = ''
      phase.value = 'idle'
      error.value = null
    } catch (caught) {
      error.value = toSourceError(caught)
      phase.value = 'error'
    }
  }

  /** Updates yt-dlp, then reads the current link again so the person does not have to. */
  async function updateReader(): Promise<void> {
    updatingYtDlp.value = true
    try {
      const version = await updateYtDlp()
      updatingYtDlp.value = false
      await submitLink(linkDraft.value)
      updatedVersion.value = version
    } catch (caught) {
      updatingYtDlp.value = false
      error.value = toSourceError(caught)
      phase.value = 'error'
    }
  }

  return {
    linkDraft,
    source,
    phase,
    error,
    updatingYtDlp,
    updatedVersion,
    isBusy,
    streamRunning,
    canContinue,
    restore,
    sync,
    submitLink,
    pickFile,
    clear,
    updateReader,
  }
})
