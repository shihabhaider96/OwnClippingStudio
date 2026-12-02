/** The ordered steps of the clip-making flow; the key doubles as route name and i18n key. */
export const STEP_KEYS = ['source', 'clips', 'style', 'results'] as const

/** Union of all step keys. */
export type StepKey = (typeof STEP_KEYS)[number]

/** URL path of each step. */
export const STEP_PATHS: Record<StepKey, string> = {
  source: '/source',
  clips: '/clips',
  style: '/style',
  results: '/results',
}

/**
 * Finds the position of a route name in the flow.
 * @returns the zero-based index, or 0 for unknown names so the indicator never breaks.
 */
export function stepIndexOf(routeName: unknown): number {
  const index = STEP_KEYS.findIndex((key) => key === routeName)
  return index === -1 ? 0 : index
}
