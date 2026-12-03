/** Typed calls of the Source step. Nothing here downloads a video. */
import { requestJson } from './client'

/** Live state of a video as reported by the site. `was_live` (finished stream) is a normal video. */
export type LiveStatus = 'not_live' | 'is_live' | 'is_upcoming' | 'post_live' | 'was_live'

/** The chosen video, in the shape the UI uses. */
export interface SourceInfo {
  id: string
  /** `link` for a web video, `file` for a file on this PC. */
  kind: 'link' | 'file'
  title: string
  channel: string | null
  durationSeconds: number | null
  thumbnailUrl: string | null
  liveStatus: LiveStatus
  /** False while a stream is live or not finished processing: clips cannot be made yet. */
  isClippable: boolean
  url: string | null
  youtubeVideoId: string | null
  extractor: string | null
  availableHeights: number[]
  /** Picture size in pixels, when known. */
  width: number | null
  height: number | null
  /** True for a phone video (taller than wide): the vertical output modes make no sense then. */
  isVertical: boolean
  /** Local files only: the file name with its extension. */
  fileName: string | null
  /** Local files only: size in bytes. */
  fileSizeBytes: number | null
  /** Local files only: the folder the file is in. */
  folder: string | null
  /** Local files only: the full path (shown as a tooltip). */
  filePath: string | null
}

/** Source as the backend sends it (snake_case). */
interface SourceDto {
  id: string
  kind: 'link' | 'file'
  title: string
  channel: string | null
  duration_seconds: number | null
  thumbnail_url: string | null
  live_status: LiveStatus
  is_clippable: boolean
  url: string | null
  youtube_video_id: string | null
  extractor: string | null
  available_heights: number[]
  width: number | null
  height: number | null
  is_vertical: boolean
  file_name: string | null
  file_size_bytes: number | null
  folder: string | null
  file_path: string | null
}

/** Answer that holds an optional source (`null` = nothing chosen or the dialog was cancelled). */
interface SourceEnvelope {
  source: SourceDto | null
}

/** Converts the backend shape into the UI shape. */
function toSourceInfo(dto: SourceDto): SourceInfo {
  return {
    id: dto.id,
    kind: dto.kind,
    title: dto.title,
    channel: dto.channel,
    durationSeconds: dto.duration_seconds,
    thumbnailUrl: dto.thumbnail_url,
    liveStatus: dto.live_status,
    isClippable: dto.is_clippable,
    url: dto.url,
    youtubeVideoId: dto.youtube_video_id,
    extractor: dto.extractor,
    availableHeights: dto.available_heights,
    width: dto.width,
    height: dto.height,
    isVertical: dto.is_vertical,
    fileName: dto.file_name,
    fileSizeBytes: dto.file_size_bytes,
    folder: dto.folder,
    filePath: dto.file_path,
  }
}

/** Converts an envelope, keeping `null`. */
function fromEnvelope(envelope: SourceEnvelope): SourceInfo | null {
  return envelope.source ? toSourceInfo(envelope.source) : null
}

/** Loads the source kept by the backend session (so a reload shows it again). */
export async function fetchCurrentSource(): Promise<SourceInfo | null> {
  return fromEnvelope(await requestJson<SourceEnvelope>('GET', '/api/source'))
}

/** Reads a link's metadata (no download) and makes it the current source. */
export async function readLink(url: string): Promise<SourceInfo> {
  return toSourceInfo(await requestJson<SourceDto>('POST', '/api/source/link', { url }))
}

/** Opens the file dialog on this PC; resolves `null` when the person cancels it. */
export async function pickLocalFile(): Promise<SourceInfo | null> {
  return fromEnvelope(await requestJson<SourceEnvelope>('POST', '/api/source/file/pick'))
}

/** Forgets the current source. */
export function clearCurrentSource(): Promise<void> {
  return requestJson<void>('DELETE', '/api/source')
}

/** Updates yt-dlp and resolves the installed version. */
export async function updateYtDlp(): Promise<string> {
  const answer = await requestJson<{ version: string }>('POST', '/api/tools/yt-dlp/update')
  return answer.version
}

/** URL the preview player uses to play the chosen local file; the id busts the browser cache. */
export function localFileUrl(sourceId: string): string {
  return `/api/source/file?v=${encodeURIComponent(sourceId)}`
}
