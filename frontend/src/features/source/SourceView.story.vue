<script setup lang="ts">
import StoryScenario from '@/core/design-system/story/StoryScenario.vue'
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { styleVideo } from '@/features/style/styleFixtures'
import { useSourceStore } from './sourceStore'
import SourceView from './SourceView.vue'

const store = useSourceStore()

const scenarios = {
  'Empty (no video chosen yet)': () => {
    store.source = null
    store.phase = 'idle'
  },
  'Reading a link (loading)': () => {
    store.source = null
    store.phase = 'reading'
  },
  'Video chosen': () => {
    store.source = styleVideo
    store.phase = 'ready'
  },
  'Link refused (error)': () => {
    store.source = null
    store.phase = 'error'
    store.error = { code: 'unavailable', detail: 'ERROR: Video unavailable' }
  },
} as const
</script>

<template>
  <Story title="Features/SourceView">
    <Variant v-for="(apply, name) in scenarios" :key="name" :title="name">
      <StoryScenario :apply="apply" />
      <ThemePair><SourceView /></ThemePair>
    </Variant>
  </Story>
</template>
