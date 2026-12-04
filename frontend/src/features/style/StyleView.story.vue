<script setup lang="ts">
import StoryScenario from '@/core/design-system/story/StoryScenario.vue'
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { stubBackend } from '@/core/design-system/story/stubBackend'
import { useSourceStore } from '@/features/source/sourceStore'
import { styleVideo } from './styleFixtures'
import StyleView from './StyleView.vue'

const answers = {
  '/api/clip-settings': { settings: null },
  '/api/style': { style: null },
  '/api/captions': {
    status: 'idle',
    error: null,
    progress: null,
    revision: 0,
    exists: false,
    outdated: false,
    ready_models: [],
    quality: 'fast',
    clips: [],
  },
}

/** Chooses a video (or none) before the screen is shown. */
function show(video: typeof styleVideo | null, backend: Parameters<typeof stubBackend>[0]): void {
  stubBackend(backend)
  useSourceStore().source = video
}
</script>

<template>
  <Story title="Features/StyleView">
    <Variant title="No video chosen yet">
      <StoryScenario :apply="() => show(null, answers)" />
      <ThemePair><StyleView /></ThemePair>
    </Variant>
    <Variant title="Video chosen, no style yet">
      <StoryScenario :apply="() => show(styleVideo, answers)" />
      <ThemePair><StyleView /></ThemePair>
    </Variant>
    <Variant title="Backend not reachable (error)">
      <StoryScenario :apply="() => show(styleVideo, 'offline')" />
      <ThemePair><StyleView /></ThemePair>
    </Variant>
  </Story>
</template>
