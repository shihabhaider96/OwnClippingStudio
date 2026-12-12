import type { ThumbnailData } from '@/core/api/thumbnailClient'

/** One clip's thumbnail for tests and stories. */
export function makeThumbnail(position: number, extra: Partial<ThumbnailData> = {}): ThumbnailData {
  return {
    position,
    status: 'ready',
    error: null,
    frameCount: 4,
    frame: 0,
    template: 'big_bottom',
    text: '',
    defaultText: 'The hardest day',
    words: ['The', 'hardest', 'day'],
    highlight: 1,
    version: 1,
    ...extra,
  }
}
