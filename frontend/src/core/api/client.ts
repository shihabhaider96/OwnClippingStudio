/** Typed client for the backend. It is the ONLY module that calls `fetch` on `/api`. */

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

/** Thrown when the backend answers with a non-2xx status. */
export class ApiError extends Error {
  /** HTTP status code returned by the backend. */
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/**
 * Fetches and parses JSON from the backend.
 * @param path - API path starting with `/api`.
 * @throws ApiError on a non-2xx response; the original network error if the server is down.
 */
async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path, { headers: { Accept: 'application/json' } })
  if (!response.ok) {
    throw new ApiError(response.status, `Request to ${path} failed with ${response.status}`)
  }
  return (await response.json()) as T
}

/** Asks the backend whether it is running and which tools it found. */
export function fetchHealth(): Promise<HealthResponse> {
  return getJson<HealthResponse>('/api/health')
}
