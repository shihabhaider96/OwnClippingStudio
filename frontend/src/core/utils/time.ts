/** Largest value accepted when parsing: 99:59:59, far beyond any video this app handles. */
const MAX_PARSED_SECONDS = 99 * 3600 + 59 * 60 + 59

/**
 * Formats a number of seconds as `h:mm:ss` (hours are not padded, e.g. `1:05:09`).
 * Negative or non-finite input is treated as 0 and fractions are floored, so the UI never shows
 * `NaN` or a minus sign.
 */
export function formatTime(totalSeconds: number): string {
  const safe = Number.isFinite(totalSeconds) ? Math.max(0, Math.floor(totalSeconds)) : 0
  const hours = Math.floor(safe / 3600)
  const minutes = Math.floor((safe % 3600) / 60)
  const seconds = safe % 60
  return `${hours}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
}

/**
 * Parses what a person types into seconds. Accepts `90` (seconds), `1:30` (m:ss) and `1:02:03`
 * (h:mm:ss). When a higher unit is present, minutes and seconds must be below 60, so `1:75` is
 * rejected instead of silently becoming 2:15.
 * @returns the seconds, or `null` when the text is not a valid time.
 */
export function parseTime(text: string): number | null {
  const parts = text.trim().split(':')
  if (parts.length > 3 || parts.some((part) => !/^\d+$/.test(part))) return null
  const numbers = parts.map(Number)
  const lowerParts = numbers.slice(1)
  if (lowerParts.some((value) => value > 59)) return null
  const total = numbers.reduce((sum, value) => sum * 60 + value, 0)
  return total > MAX_PARSED_SECONDS ? null : total
}

/**
 * A date and time for people, such as "Dec 4, 2026, 2:20 PM", in the PC's time zone.
 * @returns an empty text when `iso` is not a date.
 */
export function formatDateTime(iso: string, locale: string): string {
  const moment = new Date(iso)
  if (Number.isNaN(moment.getTime())) return ''
  return new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short' }).format(moment)
}

/**
 * Formats a moment for the clip list: `mm:ss` for videos under an hour, `h:mm:ss` otherwise, so
 * every row of one list has the same shape (`00:30`, or `1:02:05` in a long video).
 * @param seconds the moment to show
 * @param videoSeconds length of the whole video, which decides the shape
 */
export function formatClipTime(seconds: number, videoSeconds: number): string {
  if (videoSeconds >= 3600) return formatTime(seconds)
  const safe = Number.isFinite(seconds) ? Math.max(0, Math.floor(seconds)) : 0
  const minutes = Math.floor(safe / 60)
  return `${String(minutes).padStart(2, '0')}:${String(safe % 60).padStart(2, '0')}`
}
