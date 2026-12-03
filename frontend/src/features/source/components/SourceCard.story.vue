<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import type { SourceInfo } from '@/core/api/sourceClient'
import SourceCard from './SourceCard.vue'

const base: SourceInfo = {
  id: 'demo',
  kind: 'link',
  title: 'Full lecture: introduction to databases',
  channel: 'Open University',
  durationSeconds: 3 * 3600 + 25 * 60 + 9,
  thumbnailUrl: null,
  liveStatus: 'not_live',
  isClippable: true,
  url: 'https://example.com/watch',
  youtubeVideoId: null,
  extractor: 'Generic',
  availableHeights: [1080, 720],
  width: 1920,
  height: 1080,
  isVertical: false,
  fileName: null,
  fileSizeBytes: null,
  folder: null,
  filePath: null,
}
const file: SourceInfo = {
  ...base,
  kind: 'file',
  channel: null,
  title: 'holiday-2025',
  fileName: 'holiday-2025.mp4',
  fileSizeBytes: 1_842_000_000,
  folder: 'D:\\Videos\\Family',
  filePath: 'D:\\Videos\\Family\\holiday-2025.mp4',
}
const wasLive: SourceInfo = { ...base, liveStatus: 'was_live' }
const live: SourceInfo = {
  ...base,
  liveStatus: 'is_live',
  durationSeconds: null,
  isClippable: false,
}
</script>

<template>
  <Story title="Features/Source/SourceCard">
    <Variant title="Link"
      ><ThemePair><SourceCard :source="base" /></ThemePair
    ></Variant>
    <Variant title="Local file"
      ><ThemePair><SourceCard :source="file" /></ThemePair
    ></Variant>
    <Variant title="Finished live stream"
      ><ThemePair><SourceCard :source="wasLive" /></ThemePair
    ></Variant>
    <Variant title="Live now (no duration)"
      ><ThemePair><SourceCard :source="live" /></ThemePair
    ></Variant>
  </Story>
</template>
