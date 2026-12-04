/** Typed calls of the Clip Settings step. The preview grabs ONE frame; nothing is downloaded. */
import { requestJson } from './client'

/** How the clip ranges are chosen; `moments` uses the moments picked under "Find moments". */
export type SplitMode = 'auto' | 'manual' | 'moments'

/** How each clip is framed. */
export type OutputMode = 'original' | 'fit_blur' | 'follow_person' | 'center_crop'

/** One clip in seconds (whole ones, except for found moments). */
export interface ClipRangeData {
  start: number
  end: number
}

/** Everything chosen on the Clip Settings step, tied to one source. */
export interface ClipSettingsData {
  sourceId: string
  splitMode: SplitMode
  lengthSeconds: number
  clipCount: number
  startFrom: number
  manualClips: ClipRangeData[]
  outputMode: OutputMode
  /** 0 = left edge, 100 = right edge; used by the center crop. */
  cropPosition: number
}

/** Settings as the backend sends them (snake_case). */
interface ClipSettingsDto {
  source_id: string
  split_mode: SplitMode
  length_seconds: number
  clip_count: number
  start_from: number
  manual_clips: ClipRangeData[]
  output_mode: OutputMode
  crop_position: number
}

/** Converts the backend shape into the UI shape. */
function fromDto(dto: ClipSettingsDto): ClipSettingsData {
  return {
    sourceId: dto.source_id,
    splitMode: dto.split_mode,
    lengthSeconds: dto.length_seconds,
    clipCount: dto.clip_count,
    startFrom: dto.start_from,
    manualClips: dto.manual_clips.map(({ start, end }) => ({ start, end })),
    outputMode: dto.output_mode,
    cropPosition: dto.crop_position,
  }
}

/** Converts the UI shape into the backend shape. */
function toDto(data: ClipSettingsData): ClipSettingsDto {
  return {
    source_id: data.sourceId,
    split_mode: data.splitMode,
    length_seconds: data.lengthSeconds,
    clip_count: data.clipCount,
    start_from: data.startFrom,
    manual_clips: data.manualClips.map(({ start, end }) => ({ start, end })),
    output_mode: data.outputMode,
    crop_position: data.cropPosition,
  }
}

/** Loads the settings saved for the current video (`null` = none yet, use the defaults). */
export async function fetchClipSettings(): Promise<ClipSettingsData | null> {
  const answer = await requestJson<{ settings: ClipSettingsDto | null }>(
    'GET',
    '/api/clip-settings',
  )
  return answer.settings ? fromDto(answer.settings) : null
}

/** Saves the settings; the backend validates them and answers with a coded error when invalid. */
export async function saveClipSettings(data: ClipSettingsData): Promise<ClipSettingsData> {
  return fromDto(await requestJson<ClipSettingsDto>('PUT', '/api/clip-settings', toDto(data)))
}

/**
 * Address of the still preview: one frame at `seconds` framed in `mode`. It is an `<img>` source
 * (the backend answers with a JPEG), so there is no fetch here.
 */
export function previewFrameUrl(seconds: number, mode: OutputMode, position: number): string {
  const query = new URLSearchParams({
    seconds: String(seconds),
    mode,
    position: String(position),
  })
  return `/api/preview/frame?${query.toString()}`
}
