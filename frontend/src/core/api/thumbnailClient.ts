/** Typed calls of the Shorts thumbnails: read, make, change and fetch them. */
import { requestJson } from './client'

/** The looks of a thumbnail, in the order they are offered. */
export const THUMBNAIL_TEMPLATES = ['big_bottom', 'big_top', 'boxed', 'face_zoom'] as const

/** One look. */
export type ThumbnailTemplate = (typeof THUMBNAIL_TEMPLATES)[number]

/** Where the thumbnail of a clip is. */
export type ThumbnailStatus = 'none' | 'waiting' | 'making' | 'ready' | 'failed'

/** The most characters the text can have (the backend refuses more). */
export const MAX_THUMBNAIL_TEXT = 60

/** What the person chooses for one thumbnail. */
export interface ThumbnailDesign {
  /** Index of the chosen frame. */
  frame: number
  template: ThumbnailTemplate
  /** Typed words; blank means the default text. */
  text: string
  /** Index of the colored word, or `null` to let the app choose. */
  highlight: number | null
}

/** The thumbnail of one clip. */
export interface ThumbnailData extends ThumbnailDesign {
  position: number
  status: ThumbnailStatus
  /** Stable error code of the last failed attempt. */
  error: string | null
  frameCount: number
  defaultText: string
  /** The words on the picture. */
  words: string[]
  /** Goes up with every new picture, so the browser never shows an old one. */
  version: number
}

/** The thumbnails of a job's finished clips. */
export interface ThumbnailList {
  items: ThumbnailData[]
  /** True while something is waiting or being made. */
  busy: boolean
}

/** A thumbnail as the backend sends it (snake_case). */
interface ThumbnailDto extends Omit<ThumbnailData, 'frameCount' | 'defaultText'> {
  frame_count: number
  default_text: string
}

/** The list as the backend sends it. */
interface ListDto {
  items: ThumbnailDto[]
  busy: boolean
}

/** Converts one thumbnail into the UI shape. */
function fromDto({ frame_count, default_text, ...rest }: ThumbnailDto): ThumbnailData {
  return { ...rest, frameCount: frame_count, defaultText: default_text }
}

/** Converts the list into the UI shape. */
function listFromDto(dto: ListDto): ThumbnailList {
  return { items: dto.items.map(fromDto), busy: dto.busy }
}

/** Reads the thumbnails of every finished clip of a job. */
export async function fetchThumbnails(jobId: string): Promise<ThumbnailList> {
  return listFromDto(await requestJson<ListDto>('GET', `/api/jobs/${jobId}/shorts-thumbnails`))
}

/**
 * Makes thumbnails in the background.
 * @param jobId the job
 * @param position one clip to make again, or `undefined` for every clip without one
 */
export async function makeThumbnails(jobId: string, position?: number): Promise<ThumbnailList> {
  const body = { position: position ?? null }
  return listFromDto(
    await requestJson<ListDto>('POST', `/api/jobs/${jobId}/shorts-thumbnails`, body),
  )
}

/** Applies a choice; the backend writes the picture again before it answers. */
export async function changeThumbnail(
  jobId: string,
  position: number,
  design: ThumbnailDesign,
): Promise<ThumbnailData> {
  const path = `/api/jobs/${jobId}/clips/${position}/shorts-thumbnail`
  return fromDto(await requestJson<ThumbnailDto>('PUT', path, design))
}

/** Address of the finished picture; `download` makes the browser save it. */
export function thumbnailUrl(
  jobId: string,
  position: number,
  version: number,
  download = false,
): string {
  const query = download ? `download=true&v=${version}` : `v=${version}`
  return `/api/jobs/${jobId}/clips/${position}/shorts-thumbnail?${query}`
}

/** Address of an offered frame (without text). */
export function thumbnailFrameUrl(
  jobId: string,
  position: number,
  index: number,
  version: number,
): string {
  return `/api/jobs/${jobId}/clips/${position}/shorts-thumbnail/frames/${index}?v=${version}`
}

/**
 * Follows the thumbnails while some are being made (Server-Sent Events).
 * @param jobId the job
 * @param onData called with the whole list after every change
 * @param onLost called when the connection breaks
 * @returns a function that closes the stream
 */
export function followThumbnails(
  jobId: string,
  onData: (list: ThumbnailList) => void,
  onLost: () => void,
): () => void {
  const source = new EventSource(`/api/jobs/${jobId}/shorts-thumbnails/events`)
  source.onmessage = (message: MessageEvent<string>) => {
    const list = listFromDto(JSON.parse(message.data) as ListDto)
    if (!list.busy) source.close()
    onData(list)
  }
  source.onerror = () => {
    source.close()
    onLost()
  }
  return () => source.close()
}
