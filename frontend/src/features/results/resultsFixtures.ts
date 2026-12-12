import type { JobClip, JobData, JobStatus, StorageData } from '@/core/api/jobClient'

/** One clip for tests and stories; sizes and files default to a normal finished clip. */
export function makeClip(
  position: number,
  status: JobClip['status'],
  extra: Partial<JobClip> = {},
): JobClip {
  return {
    position,
    start: (position - 1) * 30,
    end: position * 30,
    lengthSeconds: 30,
    status,
    step: status === 'running' ? 'creating' : null,
    progress: status === 'done' ? 1 : 0,
    outputPath: status === 'done' ? `D:/Videos/OwnClipping/My Talk_clip${position}.mp4` : null,
    error: status === 'failed' ? 'no_internet' : null,
    sizeBytes: status === 'done' ? 12_400_000 : null,
    fileMissing: false,
    ...extra,
  }
}

/** A job with the given clips; `percent` and the running clip drive the progress card. */
export function makeJob(
  status: JobStatus,
  clips: JobClip[],
  percent = 0,
  error: string | null = null,
): JobData {
  const running = clips.find((clip) => clip.status === 'running')
  return {
    id: 'j1',
    title: 'My Talk',
    status,
    step: running?.step ?? null,
    error,
    downloadMode: 'sections',
    keepDownloads: false,
    outputDir: 'D:/Videos/OwnClipping',
    createdAt: '2026-12-04T09:20:00+00:00',
    progress: {
      jobId: 'j1',
      status,
      step: running?.step ?? null,
      clipIndex: running?.position ?? null,
      clipCount: clips.length,
      percent,
      stepFraction: null,
    },
    clips,
  }
}

/** The numbers of the Storage note. */
export const storage: StorageData = {
  freeBytes: 120 * 1024 ** 3,
  todayBytes: 25_000_000,
  todayClips: 2,
  outputDir: 'D:/Videos/OwnClipping',
}
