/** The caption choices in the order they are offered; the backend's settings are the rule. */
import type {
  CaptionHighlight,
  CaptionLanguage,
  CaptionPosition,
  CaptionQuality,
  CaptionSize,
  CaptionSource,
  CaptionTemplate,
} from '@/core/api/captionClient'

/** Caption looks; "none" first, so captions are off until chosen. */
export const CAPTION_TEMPLATES: readonly CaptionTemplate[] = [
  'none',
  'classic',
  'bold_pop',
  'word_highlight',
  'boxed',
]

export const CAPTION_POSITIONS: readonly CaptionPosition[] = ['bottom', 'middle']

export const CAPTION_SIZES: readonly CaptionSize[] = ['small', 'medium', 'large']

export const CAPTION_HIGHLIGHTS: readonly CaptionHighlight[] = ['yellow', 'green', 'pink', 'brand']

export const CAPTION_SOURCES: readonly CaptionSource[] = ['auto', 'own']

/** The fast model first, the default. */
export const CAPTION_QUALITIES: readonly CaptionQuality[] = ['fast', 'better']

/** "Auto detect" first, the default. */
export const CAPTION_LANGUAGES: readonly CaptionLanguage[] = [
  'auto',
  'en',
  'ur',
  'hi',
  'ar',
  'es',
  'fr',
  'de',
  'tr',
]

/** Reasons writing captions can fail that the screen has a text for. */
const JOB_ERROR_CODES = [
  'no_internet',
  'model_download_failed',
  'disk_full',
  'unavailable',
  'login_required',
  'ytdlp_outdated',
  'audio_failed',
  'transcription_failed',
  'ffmpeg_missing',
  'unknown',
] as const

/** Union of the writing error codes. */
export type CaptionJobErrorCode = (typeof JOB_ERROR_CODES)[number]

/** Turns the backend's code into one the screen has a text for. */
export function toJobErrorCode(code: string | null): CaptionJobErrorCode {
  return JOB_ERROR_CODES.find((known) => known === code) ?? 'unknown'
}
