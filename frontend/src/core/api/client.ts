/** Typed client for the backend. Together with `sourceClient.ts` it is the ONLY place that calls `fetch` on `/api`. */

/** Status of one external tool, as reported by `/api/health`. */
export interface ToolStatus {
  available: boolean
  version: string | null
  path: string | null
}

/** Response of `GET /api/health`. */
export interface HealthResponse {
  status: string
  tools: Record<string, ToolStatus>
}

/** Error code used when the backend cannot be reached at all (not sent by the server). */
export const BACKEND_UNREACHABLE = 'backend_unreachable'

/** Thrown when the backend answers with a non-2xx status or cannot be reached. */
export class ApiError extends Error {
  /** HTTP status code returned by the backend (0 when it could not be reached). */
  readonly status: number
  /** Stable error code from the backend (for example `login_required`), when it sent one. */
  readonly code: string | null
  /** Raw technical message from the backend, for a "technical details" line. */
  readonly detail: string

  /** Keeps what the screens need to choose a friendly text. */
  constructor(status: number, message: string, code: string | null = null, detail = '') {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.detail = detail
  }
}

/** Shape of the backend's coded error answer: `{ "error": { "code": ..., "detail": ... } }`. */
interface ErrorAnswer {
  error?: { code?: string; detail?: string }
}

/**
 * Sends a request to the backend and parses the JSON answer.
 * @param method - HTTP method.
 * @param path - API path starting with `/api`.
 * @param body - Optional JSON body.
 * @throws ApiError with code `backend_unreachable` when the server is down, or with the backend's
 *   error code and detail on a non-2xx response.
 */
export async function requestJson<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      method,
      headers: {
        Accept: 'application/json',
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, `Backend not reachable at ${path}`, BACKEND_UNREACHABLE)
  }
  if (!response.ok) {
    const answer = (await response.json().catch(() => ({}))) as ErrorAnswer
    throw new ApiError(
      response.status,
      `Request to ${path} failed with ${response.status}`,
      answer.error?.code ?? null,
      answer.error?.detail ?? '',
    )
  }
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

/** Asks the backend whether it is running and which tools it found. */
export function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>('GET', '/api/health')
}
