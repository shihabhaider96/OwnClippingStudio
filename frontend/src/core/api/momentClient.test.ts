import { afterEach, describe, expect, it, vi } from 'vitest'
import { changeMoment, fetchMoments, fetchSentences, findMoments } from './momentClient'

const dto = {
  status: 'done',
  error: null,
  progress: null,
  revision: 2,
  language: 'ur',
  quality: 'better',
  spoken: 'ur',
  moments: [
    {
      id: 'm1',
      first: 0,
      last: 2,
      start_ms: 100,
      end_ms: 20100,
      category: 'tip',
      score: 70,
      title: 'T',
      hook: 'H',
      first_words: 'F',
      selected: true,
      has_cold_open: false,
    },
  ],
  estimate_seconds: 90,
  downloads: [{ name: 'sound', size_bytes: 7 }],
  on_card: true,
}

/** Answers every request with `body`. */
function answer(body: unknown) {
  const fetch = vi
    .fn()
    .mockImplementation(async () => new Response(JSON.stringify(body), { status: 200 }))
  vi.stubGlobal('fetch', fetch)
  return fetch
}

describe('momentClient', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('reads the moments in the UI shape', async () => {
    const fetch = answer(dto)
    const data = await fetchMoments('ur', 'better')
    expect(fetch.mock.calls[0]?.[0]).toBe('/api/moments?language=ur&quality=better')
    expect(data.moments[0]).toMatchObject({ startMs: 100, firstWords: 'F', hasColdOpen: false })
    expect([data.estimateSeconds, data.downloads[0]?.sizeBytes, data.onCard]).toEqual([90, 7, true])
  })

  it('sends a search and a change in the backend shape', async () => {
    const fetch = answer(dto)
    await findMoments('auto', 'fast', true)
    await changeMoment('m1', { first: 1, last: 3 })
    expect(fetch.mock.calls.map((call) => [call[0], call[1].method, call[1].body])).toEqual([
      [
        '/api/moments/find',
        'POST',
        '{"language":"auto","quality":"fast","allow_download":true,"fresh":false}',
      ],
      ['/api/moments/m1', 'PATCH', '{"first":1,"last":3}'],
    ])
  })

  it('reads the sentences', async () => {
    answer({ sentences: [{ index: 0, start_ms: 5, end_ms: 9, text: 'Hi.' }] })
    expect(await fetchSentences()).toEqual([{ index: 0, startMs: 5, endMs: 9, text: 'Hi.' }])
  })
})
