import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  captionSettingsFromDto,
  captionSettingsToDto,
  DEFAULT_CAPTION_SETTINGS,
  editCaptionLine,
  fetchCaptions,
  followCaptions,
  type CaptionsData,
} from './captionClient'

const dto = {
  status: 'running',
  error: null,
  progress: { stage: 'transcribing', clip_number: 1, clip_count: 2, percent: 20 },
  revision: 4,
  exists: true,
  outdated: false,
  ready_models: ['fast'],
  quality: 'fast',
  clips: [{ clip_number: 1, length_ms: 30000, lines: [{ start_ms: 0, end_ms: 900, text: 'Hi' }] }],
}

/** Answers every request with `body`. */
function answer(body: unknown) {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 200 }))
  vi.stubGlobal('fetch', fetch)
  return fetch
}

/** A stand-in for the browser's event stream. */
class FakeEvents {
  static last: FakeEvents
  onmessage: ((message: { data: string }) => void) | null = null
  onerror: (() => void) | null = null
  closed = false
  /** Remembers the newest stream so the test can send through it. */
  constructor() {
    FakeEvents.last = this
  }
  /** Marks the stream closed. */
  close() {
    this.closed = true
  }
}

describe('captionClient', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('translates the captions into the UI shape', async () => {
    answer(dto)
    const captions = await fetchCaptions()
    expect(captions.progress).toEqual({
      stage: 'transcribing',
      clipNumber: 1,
      clipCount: 2,
      percent: 20,
    })
    expect(captions.readyModels).toEqual(['fast'])
    expect(captions.clips[0].lines[0]).toEqual({ startMs: 0, endMs: 900, text: 'Hi' })
  })

  it('sends one line change', async () => {
    const fetch = answer(dto)
    await editCaptionLine(2, null, 'New', 1500)
    expect(fetch).toHaveBeenCalledWith(
      '/api/captions/clips/2/lines',
      expect.objectContaining({
        body: JSON.stringify({ index: null, text: 'New', start_ms: 1500 }),
      }),
    )
  })

  it('converts the choices both ways', () => {
    const sent = captionSettingsToDto({ ...DEFAULT_CAPTION_SETTINGS, saveSubtitleFile: true })
    expect(sent.save_subtitle_file).toBe(true)
    expect(captionSettingsFromDto(sent).saveSubtitleFile).toBe(true)
  })

  it('follows the job until it ends', () => {
    vi.stubGlobal('EventSource', FakeEvents)
    const seen: CaptionsData['status'][] = []
    const lost = vi.fn()
    followCaptions((data) => seen.push(data.status), lost)
    FakeEvents.last.onmessage?.({ data: JSON.stringify(dto) })
    expect(FakeEvents.last.closed).toBe(false)
    FakeEvents.last.onmessage?.({
      data: JSON.stringify({ ...dto, status: 'done', progress: null }),
    })
    expect(FakeEvents.last.closed).toBe(true)
    expect(seen).toEqual(['running', 'done'])
    FakeEvents.last.onerror?.()
    expect(lost).toHaveBeenCalledOnce()
  })
})
