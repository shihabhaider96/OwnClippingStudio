/**
 * Story helper: answers `fetch` with canned data, so whole screens can be previewed without a
 * running backend. Histoire shows each variant on its own, so replacing `fetch` stays local.
 * A `PUT` is answered with what was sent, as the backend does for saved settings.
 * @param answers JSON answer per `/api` path (query ignored); `'offline'` makes every request fail,
 *   as when the backend is not running. Unknown paths answer 404.
 */
export function stubBackend(answers: Record<string, unknown> | 'offline'): void {
  globalThis.fetch = async (input, init) => {
    if (answers === 'offline') throw new TypeError('offline')
    if (init?.method === 'PUT') return new Response(String(init.body), { status: 200 })
    const path = String(input).split('?')[0]
    if (!(path in answers)) return new Response('{}', { status: 404 })
    return new Response(JSON.stringify(answers[path]), { status: 200 })
  }
}
