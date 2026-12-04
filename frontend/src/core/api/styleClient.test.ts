import { afterEach, describe, expect, it, vi } from 'vitest'
import { DEFAULT_CAPTION_SETTINGS } from './captionClient'
import { fetchStyle, startPreview, type StyleData } from './styleClient'

const style: StyleData = {
  sourceId: 'v1',
  intro: 'hook_text',
  outro: 'none',
  introText: 'Hi',
  outroText: '',
  captions: { ...DEFAULT_CAPTION_SETTINGS, template: 'boxed', saveSubtitleFile: true },
  aiHook: true,
  coldOpen: false,
}

const dto = {
  source_id: 'v1',
  intro: 'hook_text',
  outro: 'none',
  intro_text: 'Hi',
  outro_text: '',
  captions: {
    template: 'boxed',
    position: 'bottom',
    size: 'medium',
    highlight: 'yellow',
    source: 'auto',
    language: 'auto',
    quality: 'fast',
    save_subtitle_file: true,
  },
  ai_hook: true,
  cold_open: false,
}

/** Answers every request with `body`. */
function answer(body: unknown) {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 200 }))
  vi.stubGlobal('fetch', fetch)
  return fetch
}

describe('styleClient', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('reads the saved style, or nothing', async () => {
    answer({ style: dto })
    expect(await fetchStyle()).toEqual(style)
    answer({ style: null })
    expect(await fetchStyle()).toBeNull()
  })

  it('asks for a preview with the style in the backend shape', async () => {
    const fetch = answer({ id: 'p1', status: 'waiting', error: null })
    expect((await startPreview('captions', style, 'Sample')).id).toBe('p1')
    expect(fetch).toHaveBeenCalledWith(
      '/api/style/preview',
      expect.objectContaining({
        body: JSON.stringify({ part: 'captions', style: dto, sample_text: 'Sample' }),
      }),
    )
  })
})
