/** Units used by `formatBytes`, from small to large. */
const UNITS = ['B', 'KB', 'MB', 'GB', 'TB'] as const

/**
 * Formats a size in bytes for people, with one decimal from MB up (`1.5 GB`, `320 MB`).
 * Negative or non-finite input is shown as `0 B`, so the UI never shows `NaN`.
 */
export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B'
  const exponent = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), UNITS.length - 1)
  const value = bytes / 1024 ** exponent
  const text = exponent < 2 ? String(Math.round(value)) : value.toFixed(1).replace(/\.0$/, '')
  return `${text} ${UNITS[exponent]}`
}
