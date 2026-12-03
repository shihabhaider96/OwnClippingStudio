<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import type { SourceInfo } from '@/core/api/sourceClient'
import SourcePreview from './SourcePreview.vue'

const base: SourceInfo = {
  id: 'demo',
  kind: 'link',
  title: 'Me at the zoo',
  channel: 'jawed',
  durationSeconds: 19,
  thumbnailUrl: null,
  liveStatus: 'not_live',
  isClippable: true,
  url: 'https://www.youtube.com/watch?v=jNQXAC9IVRw',
  youtubeVideoId: 'jNQXAC9IVRw',
  extractor: 'Youtube',
  availableHeights: [240],
  width: 1920,
  height: 1080,
  isVertical: false,
  fileName: null,
  fileSizeBytes: null,
  folder: null,
  filePath: null,
}
const otherSite: SourceInfo = { ...base, youtubeVideoId: null, extractor: 'Vimeo' }
const file: SourceInfo = { ...base, kind: 'file', youtubeVideoId: null, url: null }
</script>

<template>
  <Story title="Features/Source/SourcePreview">
    <Variant title="No video yet"
      ><ThemePair><SourcePreview :source="null" /></ThemePair
    ></Variant>
    <Variant title="YouTube (embedded player)"
      ><ThemePair><SourcePreview :source="base" /></ThemePair
    ></Variant>
    <Variant title="Other site (thumbnail only)"
      ><ThemePair><SourcePreview :source="otherSite" /></ThemePair
    ></Variant>
    <Variant title="Local file (plays from this PC)"
      ><ThemePair><SourcePreview :source="file" /></ThemePair
    ></Variant>
  </Story>
</template>
