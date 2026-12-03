import { describe, expect, it } from 'vitest'
import { formatClipTime, formatTime, parseTime } from './time'

describe('formatTime', () => {
  it('formats as h:mm:ss', () => {
    expect(formatTime(0)).toBe('0:00:00')
    expect(formatTime(90)).toBe('0:01:30')
    expect(formatTime(3725)).toBe('1:02:05')
  })

  it('never shows NaN or a minus sign', () => {
    expect(formatTime(-5)).toBe('0:00:00')
    expect(formatTime(Number.NaN)).toBe('0:00:00')
    expect(formatTime(59.9)).toBe('0:00:59')
  })
})

describe('parseTime', () => {
  it('accepts seconds, m:ss and h:mm:ss', () => {
    expect(parseTime('90')).toBe(90)
    expect(parseTime('1:30')).toBe(90)
    expect(parseTime(' 1:02:03 ')).toBe(3723)
    expect(parseTime('0:00:00')).toBe(0)
  })

  it('rejects text, empty input, too many parts and minutes/seconds of 60 or more', () => {
    for (const bad of ['', 'abc', '1:2:3:4', '1:75', '1:02:60', '-5', '1.5', '1::2']) {
      expect(parseTime(bad)).toBeNull()
    }
  })
})

describe('formatClipTime', () => {
  it('uses mm:ss for videos under an hour', () => {
    expect(formatClipTime(0, 600)).toBe('00:00')
    expect(formatClipTime(90, 3599)).toBe('01:30')
  })

  it('uses h:mm:ss for long videos so all rows match', () => {
    expect(formatClipTime(30, 3600)).toBe('0:00:30')
    expect(formatClipTime(3725, 7200)).toBe('1:02:05')
  })

  it('never shows NaN or a minus sign', () => {
    expect(formatClipTime(-4, 60)).toBe('00:00')
    expect(formatClipTime(Number.NaN, 60)).toBe('00:00')
  })
})
