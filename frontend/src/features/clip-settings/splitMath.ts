/**
 * Split math for the Clip Settings step, in whole seconds. This mirrors the backend rules in
 * `backend/app/domain/clip_settings.py` so the screen can react instantly; both are tested with
 * the same cases (`shared/clip-split-cases.json`), so they cannot drift apart.
 */

/** Clip lengths offered as chips. */
export const PRESET_LENGTHS = [15, 30, 45, 60, 90] as const
/** Clip counts offered as chips. */
export const PRESET_COUNTS = [2, 5, 10, 15, 20] as const
/** Length chosen at first. */
export const DEFAULT_LENGTH = 30
/** Clip count chosen at first. */
export const DEFAULT_COUNT = 5
/** Most clips one video can be cut into. */
export const MAX_CLIPS = 100
/** Shortest clip. */
export const MIN_CLIP_SECONDS = 1
/** Crop position at first (the middle). */
export const DEFAULT_CROP_POSITION = 50

/** One clip in whole seconds. */
export interface ClipRange {
  start: number
  end: number
}

/** Why one manual clip cannot be used (`null` = fine). Codes match the backend. */
export type ManualClipError = 'clip_not_before_end' | 'clip_out_of_range'

/** The usable length of a video: its duration rounded down to whole seconds. */
export function wholeSeconds(duration: number): number {
  return Number.isFinite(duration) ? Math.max(0, Math.floor(duration)) : 0
}

/** Preset lengths that are shorter than the video; longer ones are hidden. */
export function visibleLengths(total: number): number[] {
  return PRESET_LENGTHS.filter((length) => length < total)
}

/**
 * Makes `selected` usable for a video of `total` seconds. A hidden preset becomes the longest
 * visible one; a custom length is limited to [1, total]; a video shorter than every preset is
 * used as one whole clip.
 */
export function resolveLength(selected: number, total: number): number {
  const isPreset = (PRESET_LENGTHS as readonly number[]).includes(selected)
  if (isPreset) {
    const visible = visibleLengths(total)
    if (visible.includes(selected)) return selected
    return visible.length > 0 ? visible[visible.length - 1] : Math.max(MIN_CLIP_SECONDS, total)
  }
  return Math.max(MIN_CLIP_SECONDS, Math.min(selected, Math.max(MIN_CLIP_SECONDS, total)))
}

/** How many clips fit from `start` to the end; a shorter last clip counts. */
export function availableCount(total: number, length: number, start: number): number {
  const remaining = total - start
  if (remaining <= 0 || length <= 0) return 0
  return Math.ceil(remaining / length)
}

/** `availableCount`, capped at `MAX_CLIPS`. */
export function maxCount(total: number, length: number, start: number): number {
  return Math.min(MAX_CLIPS, availableCount(total, length, start))
}

/** Preset clip counts that fit (at most `max`). */
export function visibleCounts(max: number): number[] {
  return PRESET_COUNTS.filter((count) => count <= max)
}

/** Limits a clip count to [1, max] (0 when nothing fits). */
export function resolveCount(selected: number, max: number): number {
  if (max < 1) return 0
  return Math.max(1, Math.min(selected, max))
}

/**
 * Cuts `count` clips of `length` seconds one after another from `start`. The last clip is cut
 * short at the end of the video; fewer clips are returned when the video is too short.
 */
export function splitClips(
  total: number,
  length: number,
  count: number,
  start: number,
): ClipRange[] {
  const clips: ClipRange[] = []
  if (length <= 0) return clips
  for (let index = 0; index < Math.max(0, count); index += 1) {
    const clipStart = start + index * length
    if (clipStart >= total) break
    clips.push({ start: clipStart, end: Math.min(clipStart + length, total) })
  }
  return clips
}

/** True when the final clip is shorter than the chosen length (so the person is warned). */
export function lastClipIsShort(clips: ClipRange[], length: number): boolean {
  const last = clips[clips.length - 1]
  return last !== undefined && last.end - last.start < length
}

/** Checks one manual clip; `null` means it is fine. */
export function manualClipError(start: number, end: number, total: number): ManualClipError | null {
  if (start < 0 || end > total) return 'clip_out_of_range'
  if (end - start < MIN_CLIP_SECONDS) return 'clip_not_before_end'
  return null
}
