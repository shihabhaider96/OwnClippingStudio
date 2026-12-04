/** Typed calls of the Style step: the saved style and its preview video. */
import {
  captionSettingsFromDto,
  captionSettingsToDto,
  type CaptionSettingsData,
  type CaptionSettingsDto,
} from './captionClient'
import { requestJson } from './client'

/** What happens in the first seconds of every clip. */
export type IntroTemplate = 'none' | 'hook_text' | 'title_card' | 'zoom_punch_in' | 'fade_in'
/** What happens in the last seconds of every clip. */
export type OutroTemplate = 'none' | 'follow_for_more' | 'part_teaser' | 'fade_out'
/** Which part of the first clip a preview shows. */
export type PreviewPart = 'intro' | 'outro' | 'captions'
/** Where a preview is. */
export type PreviewStatus = 'waiting' | 'rendering' | 'ready' | 'failed' | 'cancelled'

/** The style of the clips of one video; a blank text means the template's default text. */
export interface StyleData {
  sourceId: string
  intro: IntroTemplate
  outro: OutroTemplate
  introText: string
  outroText: string
  captions: CaptionSettingsData
  /** Clips made from moments: "Hook text" shows each moment's own hook line. */
  aiHook: boolean
  /** Clips made from moments: the most striking line is played first. */
  coldOpen: boolean
}

/** The state of a preview; `error` is a stable code. */
export interface PreviewState {
  id: string
  status: PreviewStatus
  error: string | null
}

/** A style as the backend sends it (snake_case). */
interface StyleDto {
  source_id: string
  intro: IntroTemplate
  outro: OutroTemplate
  intro_text: string
  outro_text: string
  captions: CaptionSettingsDto
  ai_hook: boolean
  cold_open: boolean
}

/** Converts the backend shape into the UI shape. */
function fromDto(dto: StyleDto): StyleData {
  return {
    sourceId: dto.source_id,
    intro: dto.intro,
    outro: dto.outro,
    introText: dto.intro_text,
    outroText: dto.outro_text,
    captions: captionSettingsFromDto(dto.captions),
    aiHook: dto.ai_hook,
    coldOpen: dto.cold_open,
  }
}

/** Converts the UI shape into the backend shape. */
function toDto(data: StyleData): StyleDto {
  return {
    source_id: data.sourceId,
    intro: data.intro,
    outro: data.outro,
    intro_text: data.introText,
    outro_text: data.outroText,
    captions: captionSettingsToDto(data.captions),
    ai_hook: data.aiHook,
    cold_open: data.coldOpen,
  }
}

/** Loads the style saved for the current video (`null` = none yet). */
export async function fetchStyle(): Promise<StyleData | null> {
  const answer = await requestJson<{ style: StyleDto | null }>('GET', '/api/style')
  return answer.style ? fromDto(answer.style) : null
}

/** Saves the style; the next job uses it. */
export async function saveStyle(data: StyleData): Promise<StyleData> {
  return fromDto(await requestJson<StyleDto>('PUT', '/api/style', toDto(data)))
}

/**
 * Starts rendering a preview; one that is still being made is cancelled by the backend.
 * @param sampleText shown as captions while the clip has none yet
 */
export function startPreview(
  part: PreviewPart,
  style: StyleData,
  sampleText: string,
): Promise<PreviewState> {
  return requestJson<PreviewState>('POST', '/api/style/preview', {
    part,
    style: toDto(style),
    sample_text: sampleText,
  })
}

/** Stops the preview being made. */
export function cancelPreview(): Promise<void> {
  return requestJson<void>('DELETE', '/api/style/preview')
}

/** Address of a finished preview video. */
export function previewFileUrl(previewId: string): string {
  return `/api/style/preview/${previewId}/file`
}

/**
 * Follows a preview (Server-Sent Events) until it ends.
 * @param previewId the preview to follow
 * @param onState called with the current state and every change
 * @param onLost called when the connection breaks before the preview ended
 * @returns a function that closes the stream
 */
export function followPreview(
  previewId: string,
  onState: (state: PreviewState) => void,
  onLost: () => void,
): () => void {
  const source = new EventSource(`/api/style/preview/${previewId}/events`)
  source.onmessage = (message: MessageEvent<string>) => {
    const state = JSON.parse(message.data) as PreviewState
    if (state.status !== 'waiting' && state.status !== 'rendering') source.close()
    onState(state)
  }
  source.onerror = () => {
    source.close()
    onLost()
  }
  return () => source.close()
}
