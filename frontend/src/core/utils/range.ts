/**
 * Limits a number to the closed interval [min, max]. If the bounds are inverted (max < min) the
 * lower bound wins, so callers never get a value below their minimum.
 */
export function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(value, max))
}

/** A start/end pair in seconds. */
export interface TimeRange {
  /** Where the range begins. */
  start: number
  /** Where the range ends; always at least `minLength` after `start`. */
  end: number
}

/**
 * Moves one handle of a range while keeping the other still. The moved handle stops at the
 * other handle (minus/plus `minLength`) and at the timeline edges, so the range can never
 * invert or leave [0, duration].
 * @param range the current range
 * @param handle which handle the user moved
 * @param value the position the user asked for
 * @param duration length of the whole timeline
 * @param minLength smallest allowed distance between the handles
 */
export function moveHandle(
  range: TimeRange,
  handle: 'start' | 'end',
  value: number,
  duration: number,
  minLength: number,
): TimeRange {
  if (handle === 'start') {
    return { start: clamp(value, 0, Math.max(0, range.end - minLength)), end: range.end }
  }
  return {
    start: range.start,
    end: clamp(value, Math.min(duration, range.start + minLength), duration),
  }
}
