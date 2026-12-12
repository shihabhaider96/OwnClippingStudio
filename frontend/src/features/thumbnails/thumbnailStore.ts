import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { ApiError, BACKEND_UNREACHABLE } from '@/core/api/client'
import {
  changeThumbnail,
  fetchThumbnails,
  followThumbnails,
  makeThumbnails,
  type ThumbnailData,
  type ThumbnailDesign,
  type ThumbnailList,
} from '@/core/api/thumbnailClient'

/** How long typing must pause before the picture is drawn again. */
export const TEXT_DEBOUNCE_MS = 800

/** Reasons a thumbnail action failed that the screen has a text for. */
export const THUMBNAIL_ERROR_CODES = [
  'thumbnail_not_made',
  'thumbnail_frames_failed',
  'thumbnail_render_failed',
  'thumbnail_clip_missing',
  'clip_not_ready',
  'unknown',
  BACKEND_UNREACHABLE,
] as const

/** Union of the thumbnail error codes. */
export type ThumbnailErrorCode = (typeof THUMBNAIL_ERROR_CODES)[number]

/** Turns anything thrown into a known code. */
export function toThumbnailErrorCode(error: unknown): ThumbnailErrorCode {
  const code = error instanceof ApiError ? error.code : error
  return THUMBNAIL_ERROR_CODES.find((known) => known === code) ?? 'unknown'
}

/** The choices of a thumbnail without the rest. */
function designOf(item: ThumbnailData): ThumbnailDesign {
  const { frame, template, text, highlight } = item
  return { frame, template, text, highlight }
}

/**
 * Single source of truth for the Shorts thumbnails of the job on the Results screen. The person's
 * newest choice is kept as a draft until the backend has drawn it, one request at a time.
 */
export const useThumbnailStore = defineStore('thumbnails', () => {
  const jobId = ref<string | null>(null)
  const items = ref<ThumbnailData[]>([])
  const busy = ref(false)
  /** True while a picture is being drawn after a change. */
  const saving = ref(false)
  const error = ref<ThumbnailErrorCode | null>(null)
  /** Choices not yet drawn, per clip number. */
  const drafts = ref<Record<number, ThumbnailDesign>>({})

  let stopFollowing: (() => void) | null = null
  const timers = new Map<number, ReturnType<typeof setTimeout>>()

  /** How many finished clips have no thumbnail and are not waiting for one. */
  const missingCount = computed(
    () => items.value.filter((i) => i.status === 'none' || i.status === 'failed').length,
  )

  /** The thumbnail of a clip, if the job has been read. */
  function itemOf(position: number): ThumbnailData | undefined {
    return items.value.find((item) => item.position === position)
  }

  /** What the controls show: the newest choice, drawn or not. */
  function designFor(position: number): ThumbnailDesign | null {
    const item = itemOf(position)
    return drafts.value[position] ?? (item ? designOf(item) : null)
  }

  /** Stops listening to the live stream. */
  function unfollow(): void {
    stopFollowing?.()
    stopFollowing = null
  }

  /** Keeps a list the backend sent and follows it while something is being made. */
  function apply(list: ThumbnailList): void {
    items.value = list.items
    busy.value = list.busy
    if (!list.busy) unfollow()
    else if (!stopFollowing && jobId.value) {
      stopFollowing = followThumbnails(jobId.value, apply, () => {
        stopFollowing = null
        busy.value = false
        error.value = BACKEND_UNREACHABLE
      })
    }
  }

  /** Reads the thumbnails of a job; another job starts from nothing. */
  async function load(id: string): Promise<void> {
    if (jobId.value !== id) {
      unfollow()
      items.value = []
      busy.value = false
      drafts.value = {}
      jobId.value = id
    }
    try {
      const list = await fetchThumbnails(id)
      if (jobId.value !== id) return
      error.value = null
      apply(list)
    } catch (caught) {
      error.value = toThumbnailErrorCode(caught)
    }
  }

  /** Makes one clip's thumbnail again, or every missing one when `position` is omitted. */
  async function make(position?: number): Promise<void> {
    const id = jobId.value
    if (!id) return
    error.value = null
    try {
      apply(await makeThumbnails(id, position))
    } catch (caught) {
      error.value = toThumbnailErrorCode(caught)
    }
  }

  /** Draws the draft of a clip, and again when it changed in the meantime. */
  async function save(position: number): Promise<void> {
    const id = jobId.value
    const sent = drafts.value[position]
    if (!id || !sent || saving.value) return
    saving.value = true
    error.value = null
    let failed = false
    try {
      const updated = await changeThumbnail(id, position, sent)
      items.value = items.value.map((item) => (item.position === position ? updated : item))
      if (drafts.value[position] === sent) delete drafts.value[position]
    } catch (caught) {
      failed = true
      error.value = toThumbnailErrorCode(caught)
    } finally {
      saving.value = false
    }
    // Another clip or a newer choice may have been waiting for this request to end.
    const waiting = Object.keys(drafts.value)
      .map(Number)
      .find((number) => !timers.has(number) && (!failed || drafts.value[number] !== sent))
    if (waiting !== undefined) await save(waiting)
  }

  /** Draws a clip's draft now, without waiting for typing to pause. */
  async function flush(position: number): Promise<void> {
    clearTimeout(timers.get(position))
    timers.delete(position)
    await save(position)
  }

  /** Changes a choice. Typed text is drawn after a pause, everything else at once. */
  async function edit(position: number, patch: Partial<ThumbnailDesign>): Promise<void> {
    const current = designFor(position)
    if (!current) return
    // Other words make the chosen word number meaningless.
    const reset = patch.text !== undefined ? { highlight: null } : {}
    drafts.value = { ...drafts.value, [position]: { ...current, ...patch, ...reset } }
    if (patch.text === undefined) return flush(position)
    clearTimeout(timers.get(position))
    timers.set(
      position,
      setTimeout(() => void flush(position), TEXT_DEBOUNCE_MS),
    )
  }

  return {
    jobId,
    items,
    busy,
    saving,
    error,
    missingCount,
    itemOf,
    designFor,
    load,
    make,
    edit,
    flush,
    unfollow,
  }
})
