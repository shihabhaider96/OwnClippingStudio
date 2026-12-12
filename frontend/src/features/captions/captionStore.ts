import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import {
  cancelCaptions,
  editCaptionLine,
  fetchCaptions,
  followCaptions,
  generateCaptions,
  isWriting,
  startOwnCaptions,
  uncensorCaptionWord,
  type CaptionsData,
} from '@/core/api/captionClient'
import { ApiError, BACKEND_UNREACHABLE } from '@/core/api/client'
import { useClipSettingsStore } from '@/features/clip-settings/clipSettingsStore'
import { useSourceStore } from '@/features/source/sourceStore'

/** Reasons a caption request failed that the screen has a text for. */
export const CAPTION_ERROR_CODES = [
  'no_source',
  'no_settings',
  'captions_running',
  'captions_outdated',
  'clip_not_found',
  'unknown',
  BACKEND_UNREACHABLE,
] as const

/** Union of the caption request error codes. */
export type CaptionErrorCode = (typeof CAPTION_ERROR_CODES)[number]

/** Turns anything thrown by a caption request into a known code. */
function toCaptionErrorCode(error: unknown): CaptionErrorCode {
  const code = error instanceof ApiError ? error.code : null
  return CAPTION_ERROR_CODES.find((known) => known === code) ?? 'unknown'
}

/**
 * Single source of truth for the captions of the current video. The backend owns the lines and
 * the job that writes them; this store shows them, follows the job while the Style screen is
 * open and sends the changes. The caption *choices* belong to the style store.
 */
export const useCaptionStore = defineStore('captions', () => {
  const sourceStore = useSourceStore()
  const clipSettings = useClipSettingsStore()

  const data = ref<CaptionsData | null>(null)
  const error = ref<CaptionErrorCode | null>(null)
  /** True while the Style screen is open. */
  const opened = ref(false)

  const writing = computed(() => data.value !== null && isWriting(data.value.status))
  /** Captions that fit the current clips exist. */
  const usable = computed(() => data.value?.exists === true && !data.value.outdated)
  const lineCount = computed(() =>
    (data.value?.clips ?? []).reduce((total, clip) => total + clip.lines.length, 0),
  )
  const revision = computed(() => data.value?.revision ?? 0)

  let stopFollowing: (() => void) | null = null
  /** Counts videos and visits, so answers for an older one are ignored. */
  let generation = 0

  /** Closes the progress stream; the job itself keeps running in the backend. */
  function unfollow(): void {
    stopFollowing?.()
    stopFollowing = null
  }

  /** Shows new captions and follows the job while one is writing them. */
  function apply(next: CaptionsData): void {
    data.value = next
    if (!isWriting(next.status)) {
      unfollow()
      return
    }
    if (stopFollowing || !opened.value) return
    stopFollowing = followCaptions(
      (update) => {
        data.value = update
        if (!isWriting(update.status)) stopFollowing = null
      },
      () => {
        stopFollowing = null
        error.value = BACKEND_UNREACHABLE
      },
    )
  }

  /**
   * Runs one request and shows its answer.
   * @returns true when it worked; otherwise `error` says why.
   */
  async function send(request: () => Promise<CaptionsData>): Promise<boolean> {
    const mine = generation
    try {
      const next = await request()
      if (mine !== generation) return false
      error.value = null
      apply(next)
      return true
    } catch (caught) {
      if (mine === generation) error.value = toCaptionErrorCode(caught)
      return false
    }
  }

  /** Reads the captions once the backend knows the current clips. */
  async function load(): Promise<void> {
    await clipSettings.saveNow()
    await send(fetchCaptions)
  }

  watch(
    () => sourceStore.source?.id ?? null,
    () => {
      generation += 1
      unfollow()
      data.value = null
      error.value = null
    },
  )

  // The clips may have changed since the last visit, so every visit asks again.
  watch(
    () => [opened.value, sourceStore.source?.id ?? null, clipSettings.loaded] as const,
    ([isOpen, sourceId, loaded]) => {
      if (isOpen && sourceId !== null && loaded) void load()
    },
  )

  /** Called when the Style screen opens. */
  function open(): void {
    opened.value = true
  }

  /** Called when the Style screen closes. */
  function close(): void {
    opened.value = false
    unfollow()
  }

  /** Starts writing captions; the caller saves the style (and its language) first. */
  async function generate(): Promise<boolean> {
    await clipSettings.saveNow()
    return send(generateCaptions)
  }

  /** Stops writing; clips that are finished keep their lines. */
  function cancel(): Promise<boolean> {
    return send(cancelCaptions)
  }

  /** Makes sure there are captions for the current clips that lines can be typed into. */
  async function startOwn(): Promise<boolean> {
    await clipSettings.saveNow()
    return send(startOwnCaptions)
  }

  /** Changes, adds (`index` null) or deletes (blank `text`) one line. */
  function edit(
    clipNumber: number,
    index: number | null,
    text: string,
    startMs: number,
  ): Promise<boolean> {
    return send(() => editCaptionLine(clipNumber, index, text, startMs))
  }

  /** Shows (`show`) or masks again one offensive word of a clip. */
  function uncensor(clipNumber: number, word: string, show: boolean): Promise<boolean> {
    return send(() => uncensorCaptionWord(clipNumber, word, show))
  }

  return {
    data,
    error,
    writing,
    usable,
    lineCount,
    revision,
    open,
    close,
    generate,
    cancel,
    startOwn,
    edit,
    uncensor,
  }
})
