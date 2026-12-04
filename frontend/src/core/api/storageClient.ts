/** Typed calls for the app's folders and the graphics card (both live in the Settings panel). */
import { requestJson } from './client'

/** Which of the two folders is meant. */
export type FolderKind = 'clips' | 'work'

/** Why another folder than the wanted one is in use. */
export type FolderNote = 'drive_missing' | 'folder_unavailable'

/** One folder of the app. */
export interface FolderData {
  path: string
  freeBytes: number
  note: FolderNote | null
  /** The folder that should be used instead, when there is a note. */
  wanted: string | null
}

/** How far moving the work folder is. */
export interface MoveData {
  status: 'idle' | 'moving' | 'done' | 'failed'
  percent: number
  target: string | null
  /** Stable error code of a failed move. */
  error: string | null
}

/** Both folders and the move. */
export interface FoldersData {
  clips: FolderData
  work: FolderData
  move: MoveData
}

/** Why a part of the app runs on the processor. */
export type GpuReason =
  | 'checking'
  | 'no_gpu'
  | 'driver_too_old'
  | 'encoder_missing'
  | 'libraries_missing'
  | 'check_failed'

/** Whether one part of the app can use the graphics card. */
export interface GpuPartData {
  available: boolean
  reason: GpuReason | null
}

/** The "Use graphics card" switch and what it applies to. */
export interface GraphicsData {
  enabled: boolean
  gpu: { name: string; driver: string; totalBytes: number; freeBytes: number } | null
  export: GpuPartData
  captions: GpuPartData
}

/** The backend's shape of one folder (snake_case). */
interface FolderDto {
  path: string
  free_bytes: number
  note: FolderNote | null
  wanted: string | null
}

/** The backend's shape of both folders. */
interface FoldersDto {
  clips: FolderDto
  work: FolderDto
  move: MoveData
}

/** The backend's shape of the graphics card settings. */
interface GraphicsDto {
  enabled: boolean
  gpu: { name: string; driver: string; total_bytes: number; free_bytes: number } | null
  export: GpuPartData
  captions: GpuPartData
}

/** Converts one folder into the UI shape. */
function folderFromDto(dto: FolderDto): FolderData {
  return { path: dto.path, freeBytes: dto.free_bytes, note: dto.note, wanted: dto.wanted }
}

/** Converts both folders into the UI shape. */
function foldersFromDto(dto: FoldersDto): FoldersData {
  return { clips: folderFromDto(dto.clips), work: folderFromDto(dto.work), move: dto.move }
}

/** Converts the graphics card settings into the UI shape. */
function graphicsFromDto(dto: GraphicsDto): GraphicsData {
  const gpu = dto.gpu && {
    name: dto.gpu.name,
    driver: dto.gpu.driver,
    totalBytes: dto.gpu.total_bytes,
    freeBytes: dto.gpu.free_bytes,
  }
  return { enabled: dto.enabled, gpu, export: dto.export, captions: dto.captions }
}

/** Reads both folders and their free space. */
export async function fetchFolders(): Promise<FoldersData> {
  return foldersFromDto(await requestJson<FoldersDto>('GET', '/api/folders'))
}

/** Opens the folder dialog on this PC; `null` when it was closed. */
export async function pickFolder(kind: FolderKind): Promise<string | null> {
  const answer = await requestJson<{ path: string | null }>('POST', '/api/folders/pick', { kind })
  return answer.path
}

/** Writes new clips into another folder. */
export async function chooseClipsFolder(path: string): Promise<FoldersData> {
  return foldersFromDto(await requestJson<FoldersDto>('PUT', '/api/folders/clips', { path }))
}

/** Starts moving the work folder, with the models and kept downloads. */
export async function moveWorkFolder(path: string): Promise<FoldersData> {
  return foldersFromDto(await requestJson<FoldersDto>('POST', '/api/folders/work', { path }))
}

/**
 * Follows a running move (Server-Sent Events) until it ends.
 * @param onMove called with the state now and every change
 * @param onLost called when the connection breaks before the move ended
 * @returns a function that closes the stream
 */
export function followMove(onMove: (move: MoveData) => void, onLost: () => void): () => void {
  const source = new EventSource('/api/folders/events')
  source.onmessage = (message: MessageEvent<string>) => {
    const move = JSON.parse(message.data) as MoveData
    if (move.status !== 'moving') source.close()
    onMove(move)
  }
  source.onerror = () => {
    source.close()
    onLost()
  }
  return () => source.close()
}

/** Reads the graphics card, its free memory and what can use it. */
export async function fetchGraphics(): Promise<GraphicsData> {
  return graphicsFromDto(await requestJson<GraphicsDto>('GET', '/api/graphics'))
}

/** Turns the use of the graphics card on or off. */
export async function saveGraphics(enabled: boolean): Promise<GraphicsData> {
  return graphicsFromDto(await requestJson<GraphicsDto>('PUT', '/api/graphics', { enabled }))
}
