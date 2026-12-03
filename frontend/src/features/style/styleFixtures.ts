import type { SourceInfo } from '@/core/api/sourceClient'

/** A chosen video, for the tests of the Style step. */
export const styleVideo: SourceInfo = {
  id: 'v1',
  kind: 'link',
  title: 'Talk',
  channel: null,
  durationSeconds: 100,
  thumbnailUrl: null,
  liveStatus: 'not_live',
  isClippable: true,
  url: 'https://a.com/v',
  youtubeVideoId: null,
  extractor: 'Generic',
  availableHeights: [],
  width: 1920,
  height: 1080,
  isVertical: false,
  fileName: null,
  fileSizeBytes: null,
  folder: null,
  filePath: null,
}
