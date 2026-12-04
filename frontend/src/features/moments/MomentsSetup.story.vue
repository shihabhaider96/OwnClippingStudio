<script setup lang="ts">
import StoryScenario from '@/core/design-system/story/StoryScenario.vue'
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { stubBackend } from '@/core/design-system/story/stubBackend'
import { useSourceStore } from '@/features/source/sourceStore'
import { styleVideo } from '@/features/style/styleFixtures'
import MomentsSetup from './MomentsSetup.vue'
import { useMomentsStore } from './momentsStore'

const found = {
  status: 'done',
  error: null,
  progress: null,
  revision: 2,
  language: 'auto',
  quality: 'fast',
  spoken: 'en',
  moments: [
    {
      id: 'm1',
      first: 0,
      last: 3,
      start_ms: 62000,
      end_ms: 104500,
      category: 'story',
      score: 86,
      title: 'The day the shop almost closed',
      hook: 'We had four days left',
      first_words: 'So this is something I have never told anyone',
      selected: true,
      has_cold_open: true,
    },
  ],
  estimate_seconds: 900,
  downloads: [],
  on_card: true,
}

/** Chooses a video and loads its moments. */
function show(backend: Parameters<typeof stubBackend>[0]): void {
  stubBackend(backend)
  useSourceStore().source = styleVideo
  void useMomentsStore().ensureLoaded()
}
</script>

<template>
  <Story title="Features/Moments/MomentsSetup">
    <Variant title="Moments found">
      <StoryScenario :apply="() => show({ '/api/moments': found })" />
      <ThemePair><MomentsSetup :video-seconds="3600" /></ThemePair>
    </Variant>
    <Variant title="Backend not reachable (error)">
      <StoryScenario :apply="() => show('offline')" />
      <ThemePair><MomentsSetup :video-seconds="3600" /></ThemePair>
    </Variant>
  </Story>
</template>
