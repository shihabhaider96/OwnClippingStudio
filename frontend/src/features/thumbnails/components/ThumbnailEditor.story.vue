<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { makeThumbnail } from '../thumbnailFixtures'
import ThumbnailEditor from './ThumbnailEditor.vue'

const ready = makeThumbnail(1)
const making = makeThumbnail(1, { status: 'making' })
const failed = makeThumbnail(1, { status: 'failed', frameCount: 0, words: [] })
</script>

<template>
  <Story title="Features/ThumbnailEditor">
    <Variant title="Ready"
      ><ThemePair
        ><ThumbnailEditor
          :item="ready"
          :design="ready"
          preview-src=""
          :frame-srcs="['', '', '', '']" /></ThemePair
    ></Variant>
    <Variant title="Making"
      ><ThemePair
        ><ThumbnailEditor
          :item="making"
          :design="making"
          :preview-src="null"
          :frame-srcs="[]" /></ThemePair
    ></Variant>
    <Variant title="Failed"
      ><ThemePair
        ><ThumbnailEditor
          :item="failed"
          :design="failed"
          :preview-src="null"
          :frame-srcs="[]"
          error-text="The pictures of this clip could not be read." /></ThemePair
    ></Variant>
  </Story>
</template>
