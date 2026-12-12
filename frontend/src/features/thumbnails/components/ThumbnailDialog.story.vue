<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { makeThumbnail } from '../thumbnailFixtures'
import { useThumbnailStore } from '../thumbnailStore'
import ThumbnailDialog from './ThumbnailDialog.vue'

const store = useThumbnailStore()
store.items = [makeThumbnail(1, { version: 0 })]
</script>

<template>
  <Story title="Features/ThumbnailDialog">
    <Variant title="Closed"
      ><ThemePair><ThumbnailDialog job-id="j1" :position="null" /></ThemePair
    ></Variant>
    <Variant title="Open"><ThumbnailDialog job-id="j1" :position="1" /></Variant>
  </Story>
</template>
