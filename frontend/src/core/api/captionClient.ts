/** Typed calls of the captions: the choices, the written lines and the job that writes them. */
import { requestJson } from './client'

/** How captions look; `none` means no captions. */
export type CaptionTemplate = 'none' | 'classic' | 'bold_pop' | 'word_highlight' | 'boxed'
/** Where captions sit inside the safe area. */
export type CaptionPosition = 'bottom' | 'middle'
/** How big captions are. */
export type CaptionSize = 'small' | 'medium' | 'large'
/** The color of the word being spoken. */
export type CaptionHighlight = 'yellow' | 'green' | 'pink' | 'brand'
/** Where the words come from: speech-to-text, or typed by the person. */
export type CaptionSource = 'auto' | 'own'
/** The spoken language for speech-to-text. */
export type CaptionLanguage = 'auto' | 'en' | 'ur' | 'hi' | 'ar' | 'es' | 'fr' | 'de' | 'tr'

/** Which speech model writes the captions: `fast` (base) or `better` (small). */
export type CaptionQuality = 'fast' | 'better'

/** Everything chosen for captions. */
export interface CaptionSettingsData {
  template: CaptionTemplate
  position: CaptionPosition
  size: CaptionSize
  highlight: CaptionHighlight
  source: CaptionSource
  language: CaptionLanguage
  /** Also save an `.srt` file next to each clip. */
  saveSubtitleFile: boolean
  quality: CaptionQuality
}

/** The caption choices of a new video: no captions. */
export const DEFAULT_CAPTION_SETTINGS: Readonly<CaptionSettingsData> = {
  template: 'none',
  position: 'bottom',
  size: 'medium',
  highlight: 'yellow',
  source: 'auto',
  language: 'auto',
  saveSubtitleFile: false,
  quality: 'fast',
}

/** The caption choices as the backend sends them (snake_case). */
export interface CaptionSettingsDto extends Omit<CaptionSettingsData, 'saveSubtitleFile'> {
  save_subtitle_file: boolean
}

/** Converts the backend shape of the choices into the UI shape. */
export function captionSettingsFromDto(dto: CaptionSettingsDto): CaptionSettingsData {
  const { save_subtitle_file: saveSubtitleFile, ...rest } = dto
  return { ...rest, saveSubtitleFile }
}

/** Converts the UI shape of the choices into the backend shape. */
export function captionSettingsToDto(data: CaptionSettingsData): CaptionSettingsDto {
  const { saveSubtitleFile, ...rest } = data
  return { ...rest, save_subtitle_file: saveSubtitleFile }
}

/** Where the writing of captions is; `idle` means nothing was written (or the person types). */
export type CaptionStatus = 'idle' | 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
/** What a running caption job is doing. */
export type CaptionStage = 'waiting' | 'downloading_model' | 'getting_audio' | 'transcribing'

/** How far the running caption job is; `percent` is 0 to 100. */
export interface CaptionProgress {
  stage: CaptionStage
  clipNumber: number
  clipCount: number
  percent: number
}

/** One caption line; times are milliseconds from the start of its clip. */
export interface CaptionLine {
  startMs: number
  endMs: number
  text: string
}

/** One current clip and its lines. */
export interface ClipCaptions {
  clipNumber: number
  lengthMs: number
  lines: CaptionLine[]
  /** Offensive words of the lines and how they are shown in the finished clip. */
  maskedWords: MaskedWord[]
}

/** One offensive word: masked in the clip (`shown`) unless the person unmasked it. */
export interface MaskedWord {
  word: string
  shown: string
  uncensored: boolean
}

/** The captions of the current video. */
export interface CaptionsData {
  status: CaptionStatus
  /** Stable code of why writing failed. */
  error: string | null
  progress: CaptionProgress | null
  /** Grows with every change of the lines. */
  revision: number
  /** Captions exist for this video (they may be outdated). */
  exists: boolean
  /** The clips changed after the captions were written. */
  outdated: boolean
  /** The speech models already downloaded to this PC. */
  readyModels: CaptionQuality[]
  /** The model of these captions (the one being downloaded or used while writing). */
  quality: CaptionQuality
  /** The current clips with their lines; empty while there are no captions that fit them. */
  clips: ClipCaptions[]
  /** "Hide bad words in captions" is on. */
  hideBadWords: boolean
}

/** The captions as the backend sends them (snake_case). */
interface CaptionsDto {
  status: CaptionStatus
  error: string | null
  progress: {
    stage: CaptionStage
    clip_number: number
    clip_count: number
    percent: number
  } | null
  revision: number
  exists: boolean
  outdated: boolean
  ready_models: CaptionQuality[]
  quality: CaptionQuality
  clips: {
    clip_number: number
    length_ms: number
    lines: { start_ms: number; end_ms: number; text: string }[]
    masked_words: { word: string; shown: string; uncensored: boolean }[]
  }[]
  hide_bad_words: boolean
}

/** Converts the backend shape into the UI shape. */
function fromDto(dto: CaptionsDto): CaptionsData {
  return {
    status: dto.status,
    error: dto.error,
    progress: dto.progress && {
      stage: dto.progress.stage,
      clipNumber: dto.progress.clip_number,
      clipCount: dto.progress.clip_count,
      percent: dto.progress.percent,
    },
    revision: dto.revision,
    exists: dto.exists,
    outdated: dto.outdated,
    readyModels: dto.ready_models,
    quality: dto.quality,
    clips: dto.clips.map((clip) => ({
      clipNumber: clip.clip_number,
      lengthMs: clip.length_ms,
      lines: clip.lines.map((line) => ({
        startMs: line.start_ms,
        endMs: line.end_ms,
        text: line.text,
      })),
      maskedWords: clip.masked_words,
    })),
    hideBadWords: dto.hide_bad_words,
  }
}

/** Sends a caption request and returns the captions afterwards. */
async function request(method: string, path: string, body?: unknown): Promise<CaptionsData> {
  return fromDto(await requestJson<CaptionsDto>(method, `/api/captions${path}`, body))
}

/** Reads the captions of the current video. */
export function fetchCaptions(): Promise<CaptionsData> {
  return request('GET', '')
}

/** Starts writing captions for the current clips; earlier lines are replaced. */
export function generateCaptions(): Promise<CaptionsData> {
  return request('POST', '/generate')
}

/** Stops writing; clips that are finished keep their lines. */
export function cancelCaptions(): Promise<CaptionsData> {
  return request('POST', '/cancel')
}

/** Starts (or keeps) a set of captions the person types. */
export function startOwnCaptions(): Promise<CaptionsData> {
  return request('POST', '/own')
}

/**
 * Changes one caption line.
 * @param clipNumber the clip, starting at 1
 * @param index the line to change, or `null` to add one
 * @param text the words; blank text deletes the line
 * @param startMs when the line appears, from the start of the clip
 */
export function editCaptionLine(
  clipNumber: number,
  index: number | null,
  text: string,
  startMs: number,
): Promise<CaptionsData> {
  return request('POST', `/clips/${clipNumber}/lines`, { index, text, start_ms: startMs })
}

/** Shows (`show`) or masks again one offensive word in the finished clip `clipNumber`. */
export function uncensorCaptionWord(
  clipNumber: number,
  word: string,
  show: boolean,
): Promise<CaptionsData> {
  return request('POST', `/clips/${clipNumber}/uncensor`, { word, show })
}

/** True while a caption job still has work to do. */
export function isWriting(status: CaptionStatus): boolean {
  return status === 'queued' || status === 'running'
}

/**
 * Follows the caption job (Server-Sent Events) until it ends.
 * @param onData called with the current captions and every change
 * @param onLost called when the connection breaks before the job ended
 * @returns a function that closes the stream
 */
export function followCaptions(
  onData: (data: CaptionsData) => void,
  onLost: () => void,
): () => void {
  const source = new EventSource('/api/captions/events')
  source.onmessage = (message: MessageEvent<string>) => {
    const data = fromDto(JSON.parse(message.data) as CaptionsDto)
    if (!isWriting(data.status)) source.close()
    onData(data)
  }
  source.onerror = () => {
    source.close()
    onLost()
  }
  return () => source.close()
}
