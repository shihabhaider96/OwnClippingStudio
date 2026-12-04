/** Small rules of the Find moments screen that need no store. */
import type { CaptionLanguage } from '@/core/api/captionClient'
import type { MomentSentence } from '@/core/api/momentClient'

/** Languages the fast speech model writes poorly. */
export function recommendsBetter(language: CaptionLanguage | string | null): boolean {
  return language === 'ur' || language === 'hi'
}

/** Whole minutes an estimate in seconds rounds to; at least one. */
export function estimateMinutes(seconds: number): number {
  return Math.max(1, Math.round(seconds / 60))
}

/** Why a search failed that the screen has a text for. */
export const SEARCH_FAILURES = [
  'no_speech',
  'model_failed',
  'model_download_failed',
  'no_internet',
  'disk_full',
  'audio_failed',
  'ffmpeg_missing',
  'transcription_failed',
  'download_failed',
  'unavailable',
  'unexpected',
] as const

/** Union of the search failure codes. */
export type SearchFailure = (typeof SEARCH_FAILURES)[number]

/** A failure code the screen knows; everything else counts as unexpected. */
export function searchFailure(code: string | null): SearchFailure {
  return SEARCH_FAILURES.find((known) => known === code) ?? 'unexpected'
}

/** Sentences offered on each side of a moment when it is adjusted. */
const ADJUST_REACH = 8

/** The sentences "Adjust" offers: the moment and some before and after it. */
export function adjustWindow(
  sentences: readonly MomentSentence[],
  first: number,
  last: number,
): MomentSentence[] {
  return sentences.slice(Math.max(0, first - ADJUST_REACH), last + ADJUST_REACH + 1)
}
