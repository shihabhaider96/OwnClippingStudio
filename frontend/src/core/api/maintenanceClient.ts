/** Typed calls of the Settings panel: how much space temporary files take, and deleting them. */
import { requestJson } from './client'

/** Space that can be freed. */
export interface TemporaryFilesData {
  /** Temporary files and remembered pictures. */
  temporaryBytes: number
  /** Full downloads kept on purpose ("Keep downloaded videos"). */
  keptBytes: number
}

/** What a clean-up freed, and what is left. */
export interface ClearedFilesData extends TemporaryFilesData {
  freedBytes: number
}

/** The backend's shape (snake_case). */
interface TemporaryFilesDto {
  temporary_bytes: number
  kept_bytes: number
}

/** Converts the backend shape into the UI shape. */
function fromDto(dto: TemporaryFilesDto): TemporaryFilesData {
  return { temporaryBytes: dto.temporary_bytes, keptBytes: dto.kept_bytes }
}

/** Reads how much space temporary files and kept downloads take. */
export async function fetchTemporaryFiles(): Promise<TemporaryFilesData> {
  return fromDto(await requestJson<TemporaryFilesDto>('GET', '/api/temporary-files'))
}

/**
 * Deletes the temporary files.
 * @param includeKept also delete the full downloads that were kept
 */
export async function clearTemporaryFiles(includeKept: boolean): Promise<ClearedFilesData> {
  const answer = await requestJson<TemporaryFilesDto & { freed_bytes: number }>(
    'POST',
    '/api/temporary-files/clear',
    { include_kept: includeKept },
  )
  return { ...fromDto(answer), freedBytes: answer.freed_bytes }
}
