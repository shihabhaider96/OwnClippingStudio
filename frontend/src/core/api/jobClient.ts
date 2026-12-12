/** Typed calls of the processing engine: start a job, read it, cancel it, follow its progress. */
import type { CaptionLanguage } from './captionClient'
import { requestJson } from './client'

/** State of a whole job. */
export type JobStatus = 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
/** State of one clip. */
export type ClipStatus = 'queued' | 'running' | 'done' | 'failed' | 'cancelled' | 'deleted'
/** What the engine is doing right now. */
export type JobStep = 'downloading' | 'finding_speaker' | 'creating'
/** How the video is fetched for this job. */
export type DownloadMode = 'local_file' | 'sections' | 'full' | 'cached'

/** One progress update; also the first message of the live stream. */
export interface JobProgress {
  jobId: string
  status: JobStatus
  step: JobStep | null
  /** 1-based number of the clip being made, or `null` between clips. */
  clipIndex: number | null
  clipCount: number
  /** Overall progress, 0 to 100. */
  percent: number
  /** Progress of the current step, 0 to 1, when known. */
  stepFraction: number | null
}

/** One clip of a job. */
export interface JobClip {
  position: number
  start: number
  end: number
  status: ClipStatus
  step: JobStep | null
  /** 0 to 1. */
  progress: number
  outputPath: string | null
  /** Stable error code when the clip failed. */
  error: string | null
  /** Size of the finished file in bytes, or `null` when there is none. */
  sizeBytes: number | null
  /** True when the clip is finished but its file is no longer on the PC. */
  fileMissing: boolean
  /** Length of the finished clip in seconds, with the cold open, intro and outro. */
  lengthSeconds: number
}

/** A job with its clips. */
export interface JobData {
  id: string
  title: string
  status: JobStatus
  step: JobStep | null
  error: string | null
  downloadMode: DownloadMode
  keepDownloads: boolean
  outputDir: string
  /** When the job was started (ISO time). */
  createdAt: string
  progress: JobProgress
  clips: JobClip[]
}

/** Settings of the whole app. */
export interface AppSettingsData {
  keepDownloads: boolean
  /** The language the person's videos are usually in. */
  myLanguage: CaptionLanguage
  /** Offensive words are masked in captions and the `.srt`. */
  hideBadWords: boolean
}

/** Progress as the backend sends it (snake_case). */
interface ProgressDto {
  job_id: string
  status: JobStatus
  step: JobStep | null
  clip_index: number | null
  clip_count: number
  percent: number
  step_percent: number | null
}

/** A clip as the backend sends it. */
interface ClipDto {
  position: number
  start: number
  end: number
  status: ClipStatus
  step: JobStep | null
  progress: number
  output_path: string | null
  error: string | null
  size_bytes: number | null
  file_missing: boolean
  length_seconds: number
}

/** A job as the backend sends it. */
interface JobDto {
  id: string
  title: string
  status: JobStatus
  step: JobStep | null
  error: string | null
  download_mode: DownloadMode
  keep_downloads: boolean
  output_dir: string
  created_at: string
  progress: ProgressDto
  clips: ClipDto[]
}

/** Converts a progress message into the UI shape. */
export function progressFromDto(dto: ProgressDto): JobProgress {
  return {
    jobId: dto.job_id,
    status: dto.status,
    step: dto.step,
    clipIndex: dto.clip_index,
    clipCount: dto.clip_count,
    percent: dto.percent,
    stepFraction: dto.step_percent,
  }
}

/** Converts a job into the UI shape. */
function jobFromDto(dto: JobDto): JobData {
  return {
    id: dto.id,
    title: dto.title,
    status: dto.status,
    step: dto.step,
    error: dto.error,
    downloadMode: dto.download_mode,
    keepDownloads: dto.keep_downloads,
    outputDir: dto.output_dir,
    createdAt: dto.created_at,
    progress: progressFromDto(dto.progress),
    clips: dto.clips.map((clip) => ({
      position: clip.position,
      start: clip.start,
      end: clip.end,
      status: clip.status,
      step: clip.step,
      progress: clip.progress,
      outputPath: clip.output_path,
      error: clip.error,
      sizeBytes: clip.size_bytes,
      fileMissing: clip.file_missing,
      lengthSeconds: clip.length_seconds,
    })),
  }
}

/**
 * Starts making the clips of the current video with its saved clip settings.
 * @param sourceId the video on the screen; the backend refuses when another one was chosen since
 */
export async function startJob(sourceId: string | null): Promise<JobData> {
  return jobFromDto(await requestJson<JobDto>('POST', '/api/jobs', { source_id: sourceId }))
}

/** The newest jobs first, for the history on the Results screen. */
export async function fetchJobHistory(): Promise<JobData[]> {
  const answer = await requestJson<{ jobs: JobDto[] }>('GET', '/api/jobs')
  return answer.jobs.map(jobFromDto)
}

/** The most recent job (`null` when none was started yet), so a reload can show it again. */
export async function fetchLatestJob(): Promise<JobData | null> {
  const answer = await requestJson<{ job: JobDto | null }>('GET', '/api/jobs/latest')
  return answer.job ? jobFromDto(answer.job) : null
}

/** Reads one job with its clips. */
export async function fetchJob(jobId: string): Promise<JobData> {
  return jobFromDto(await requestJson<JobDto>('GET', `/api/jobs/${jobId}`))
}

/** Stops a job: the running step is killed and its temporary files are deleted. */
export async function cancelJob(jobId: string): Promise<JobData> {
  return jobFromDto(await requestJson<JobDto>('POST', `/api/jobs/${jobId}/cancel`))
}

/** Deletes a finished clip's file from the PC. The clip keeps its number (it shows as deleted). */
export async function deleteClip(jobId: string, position: number): Promise<JobData> {
  return jobFromDto(await requestJson<JobDto>('DELETE', `/api/jobs/${jobId}/clips/${position}`))
}

/**
 * Makes failed clips again.
 * @param jobId the job
 * @param position one clip number, or `undefined` for every failed clip
 */
export async function retryClips(jobId: string, position?: number): Promise<JobData> {
  const path =
    position === undefined
      ? `/api/jobs/${jobId}/retry`
      : `/api/jobs/${jobId}/clips/${position}/retry`
  return jobFromDto(await requestJson<JobDto>('POST', path))
}

/**
 * Shows the output folder in Explorer on the PC that runs the backend.
 * @param jobId the job
 * @param position a clip to highlight, or `undefined` for the folder only
 */
export async function openFolder(jobId: string, position?: number): Promise<void> {
  const query = position === undefined ? '' : `?position=${position}`
  await requestJson<void>('POST', `/api/jobs/${jobId}/open-folder${query}`)
}

/** The numbers of the "Storage" note. */
export interface StorageData {
  freeBytes: number
  todayBytes: number
  todayClips: number
  outputDir: string
}

/** Reads free disk space and the size of the clips made today. */
export async function fetchStorage(): Promise<StorageData> {
  const answer = await requestJson<{
    free_bytes: number
    today_bytes: number
    today_clips: number
    output_dir: string
  }>('GET', '/api/storage')
  return {
    freeBytes: answer.free_bytes,
    todayBytes: answer.today_bytes,
    todayClips: answer.today_clips,
    outputDir: answer.output_dir,
  }
}

/** Address of a finished clip's video; `download` makes the browser save it instead of playing. */
export function clipFileUrl(jobId: string, position: number, download = false): string {
  return `/api/jobs/${jobId}/clips/${position}/file${download ? '?download=true' : ''}`
}

/** Address of a finished clip's small picture. */
export function clipThumbnailUrl(jobId: string, position: number): string {
  return `/api/jobs/${jobId}/clips/${position}/thumbnail`
}

/** The settings as the backend sends them (snake_case). */
interface AppSettingsDto {
  keep_downloads: boolean
  my_language: CaptionLanguage
  hide_bad_words: boolean
}

/** Converts the backend shape of the app settings into the UI shape. */
function appSettingsFromDto(dto: AppSettingsDto): AppSettingsData {
  return {
    keepDownloads: dto.keep_downloads,
    myLanguage: dto.my_language,
    hideBadWords: dto.hide_bad_words,
  }
}

/** Reads the settings of the whole app. */
export async function fetchAppSettings(): Promise<AppSettingsData> {
  return appSettingsFromDto(await requestJson<AppSettingsDto>('GET', '/api/app-settings'))
}

/** Saves the given settings of the whole app; the others stay as they are. */
export async function saveAppSettings(change: Partial<AppSettingsData>): Promise<AppSettingsData> {
  const body: Partial<AppSettingsDto> = {}
  if (change.keepDownloads !== undefined) body.keep_downloads = change.keepDownloads
  if (change.myLanguage !== undefined) body.my_language = change.myLanguage
  if (change.hideBadWords !== undefined) body.hide_bad_words = change.hideBadWords
  return appSettingsFromDto(await requestJson<AppSettingsDto>('PUT', '/api/app-settings', body))
}

/**
 * Follows the live progress of a job (Server-Sent Events). The first message is the current
 * state; the stream ends by itself when the job is over.
 * @param jobId the job to follow
 * @param onProgress called for every update
 * @param onLost called when the connection breaks, so the caller can read the job again
 * @returns a function that closes the stream
 */
export function followJob(
  jobId: string,
  onProgress: (progress: JobProgress) => void,
  onLost: () => void,
): () => void {
  const source = new EventSource(`/api/jobs/${jobId}/events`)
  source.onmessage = (message: MessageEvent<string>) => {
    const progress = progressFromDto(JSON.parse(message.data) as ProgressDto)
    onProgress(progress)
    if (progress.status !== 'queued' && progress.status !== 'running') source.close()
  }
  source.onerror = () => {
    source.close()
    onLost()
  }
  return () => source.close()
}

/** Free and needed bytes parsed from the detail of a `not_enough_space` error. */
export interface SpaceShortage {
  needed: number
  free: number
}

/**
 * Reads the numbers out of the backend's `needed=..;free=..` detail.
 * @returns the numbers, or `null` when the detail has another shape.
 */
export function parseSpaceShortage(detail: string): SpaceShortage | null {
  const values = Object.fromEntries(detail.split(';').map((part) => part.split('=')))
  const needed = Number(values.needed)
  const free = Number(values.free)
  return Number.isFinite(needed) && Number.isFinite(free) && values.needed && values.free
    ? { needed, free }
    : null
}
