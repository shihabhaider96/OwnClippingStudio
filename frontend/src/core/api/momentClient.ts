/** Typed calls of "Find moments": search a video, follow the search, pick and adjust moments. */
import type { CaptionLanguage, CaptionQuality } from './captionClient'
import { requestJson } from './client'

/** Why a moment is worth watching. */
export const MOMENT_CATEGORIES = [
  'funny',
  'angry',
  'emotional',
  'story',
  'opinion',
  'tip',
  'surprising',
] as const

/** Union of the categories. */
export type MomentCategory = (typeof MOMENT_CATEGORIES)[number]

/** Where a search is. */
export type MomentStatus = 'queued' | 'running' | 'done' | 'failed' | 'cancelled'

/** What a running search is doing. */
export type MomentStage =
  'waiting' | 'downloading_models' | 'getting_audio' | 'listening' | 'finding' | 'checking'

/** One found moment; times are milliseconds from the start of the video. */
export interface Moment {
  id: string
  /** First and last sentence (inclusive). */
  first: number
  last: number
  startMs: number
  endMs: number
  category: MomentCategory
  /** 0 to 100. */
  score: number
  title: string
  hook: string
  firstWords: string
  selected: boolean
  hasColdOpen: boolean
  /** Below the score limit: shown only because the list would be empty, or on "Show more". */
  lowConfidence: boolean
}

/** How far a running search is; `percent` is 0 to 100. */
export interface MomentProgress {
  stage: MomentStage
  percent: number
}

/** Something that is downloaded before the first search. */
export interface MomentDownload {
  name: 'speech' | 'runtime' | 'language' | 'sound'
  sizeBytes: number
}

/** The moments of the current video and the state of its search. */
export interface MomentsData {
  /** `null` while this video was never searched. */
  status: MomentStatus | null
  /** Stable code of why the search failed. */
  error: string | null
  progress: MomentProgress | null
  /** Grows with every change of the list. */
  revision: number
  /** The choices of the stored search, or the ones asked about. */
  language: CaptionLanguage
  quality: CaptionQuality
  /** The language the words turned out to be in. */
  spoken: string | null
  /** Best first. */
  moments: Moment[]
  /** How long a search with these choices is expected to take. */
  estimateSeconds: number
  downloads: MomentDownload[]
  /** The graphics card is used. */
  onCard: boolean
  /** "Show more moments" lowers the score limit. */
  showMore: boolean
}

/** A sentence of the searched video: where a moment may start and end. */
export interface MomentSentence {
  index: number
  startMs: number
  endMs: number
  text: string
}

/** What can be changed on one moment. */
export interface MomentChange {
  selected?: boolean
  first?: number
  last?: number
  hook?: string
}

/** A moment as the backend sends it (snake_case). */
interface MomentDto {
  id: string
  first: number
  last: number
  start_ms: number
  end_ms: number
  category: MomentCategory
  score: number
  title: string
  hook: string
  first_words: string
  selected: boolean
  has_cold_open: boolean
  lower_confidence: boolean
}

/** The answer of the moment routes (snake_case). */
export interface MomentsDto {
  status: MomentStatus | null
  error: string | null
  progress: MomentProgress | null
  revision: number
  language: CaptionLanguage
  quality: CaptionQuality
  spoken: string | null
  moments: MomentDto[]
  estimate_seconds: number
  downloads: { name: MomentDownload['name']; size_bytes: number }[]
  on_card: boolean
  show_more: boolean
}

/** Converts one moment into the UI shape. */
function momentFromDto(dto: MomentDto): Moment {
  const {
    start_ms: startMs,
    end_ms: endMs,
    first_words: firstWords,
    has_cold_open: hasColdOpen,
    lower_confidence: lowConfidence,
    ...rest
  } = dto
  return { ...rest, startMs, endMs, firstWords, hasColdOpen, lowConfidence }
}

/** Converts the backend shape into the UI shape. */
function fromDto(dto: MomentsDto): MomentsData {
  return {
    status: dto.status,
    error: dto.error,
    progress: dto.progress,
    revision: dto.revision,
    language: dto.language,
    quality: dto.quality,
    spoken: dto.spoken,
    moments: dto.moments.map(momentFromDto),
    estimateSeconds: dto.estimate_seconds,
    downloads: dto.downloads.map((item) => ({ name: item.name, sizeBytes: item.size_bytes })),
    onCard: dto.on_card,
    showMore: dto.show_more,
  }
}

/** Sends a moment request and returns the moments afterwards. */
async function request(method: string, path: string, body?: unknown): Promise<MomentsData> {
  return fromDto(await requestJson<MomentsDto>(method, `/api/moments${path}`, body))
}

/** Reads the moments; the estimate and downloads are for the given choices (or the stored ones). */
export function fetchMoments(
  language?: CaptionLanguage,
  quality?: CaptionQuality,
): Promise<MomentsData> {
  const query = new URLSearchParams()
  if (language) query.set('language', language)
  if (quality) query.set('quality', quality)
  const text = query.toString()
  return request('GET', text ? `?${text}` : '')
}

/**
 * Starts a search; `allowDownload` is the person's agreement to fetch missing models. The same
 * video gives the same moments again; `fresh` ("Search again") asks for new ones on purpose.
 */
export function findMoments(
  language: CaptionLanguage,
  quality: CaptionQuality,
  allowDownload: boolean,
  fresh = false,
): Promise<MomentsData> {
  return request('POST', '/find', { language, quality, allow_download: allowDownload, fresh })
}

/** Lowers (or restores) the score limit of the list. */
export function showMoreMoments(enabled: boolean): Promise<MomentsData> {
  return request('PUT', '/show-more', { enabled })
}

/** Stops the search; what was transcribed is kept. */
export function cancelSearch(): Promise<MomentsData> {
  return request('POST', '/cancel')
}

/** Ticks or unticks moments; `ids` of `null` means all of them. */
export function selectMoments(ids: string[] | null, selected: boolean): Promise<MomentsData> {
  return request('POST', '/select', { ids, selected })
}

/** Ticks, moves or renames the hook of one moment. */
export function changeMoment(id: string, change: MomentChange): Promise<MomentsData> {
  return request('PATCH', `/${encodeURIComponent(id)}`, change)
}

/** The sentences of the searched video. */
export async function fetchSentences(): Promise<MomentSentence[]> {
  const answer = await requestJson<{
    sentences: { index: number; start_ms: number; end_ms: number; text: string }[]
  }>('GET', '/api/moments/sentences')
  return answer.sentences.map((s) => ({
    index: s.index,
    startMs: s.start_ms,
    endMs: s.end_ms,
    text: s.text,
  }))
}

/** True while a search still has work to do. */
export function isSearching(status: MomentStatus | null): boolean {
  return status === 'queued' || status === 'running'
}

/**
 * Follows the search (Server-Sent Events) until it ends.
 * @param onData called with the current moments and every change
 * @param onLost called when the connection breaks before the search ended
 * @returns a function that closes the stream
 */
export function followSearch(onData: (data: MomentsData) => void, onLost: () => void): () => void {
  const source = new EventSource('/api/moments/events')
  source.onmessage = (message: MessageEvent<string>) => {
    const data = fromDto(JSON.parse(message.data) as MomentsDto)
    if (!isSearching(data.status)) source.close()
    onData(data)
  }
  source.onerror = () => {
    source.close()
    onLost()
  }
  return () => source.close()
}
