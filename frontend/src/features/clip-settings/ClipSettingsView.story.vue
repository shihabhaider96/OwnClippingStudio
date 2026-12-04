<script setup lang="ts">
import StoryScenario from '@/core/design-system/story/StoryScenario.vue'
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { stubBackend } from '@/core/design-system/story/stubBackend'
import { useSourceStore } from '@/features/source/sourceStore'
import { styleVideo } from '@/features/style/styleFixtures'
import ClipSettingsView from './ClipSettingsView.vue'

const answers = {
  '/api/clip-settings': { settings: null },
  '/api/app-settings': { keep_downloads: false },
}

/** Chooses a video (or none) before the screen is shown. */
function show(video: typeof styleVideo | null, backend: Parameters<typeof stubBackend>[0]): void {
  stubBackend(backend)
  useSourceStore().source = video
}
</script>

<template>
  <Story title="Features/ClipSettingsView">
    <Variant title="No video chosen yet">
      <StoryScenario :apply="() => show(null, answers)" />
      <ThemePair><ClipSettingsView /></ThemePair>
    </Variant>
    <Variant title="Auto split">
      <StoryScenario :apply="() => show(styleVideo, answers)" />
      <ThemePair><ClipSettingsView /></ThemePair>
    </Variant>
    <Variant title="Vertical video">
      <StoryScenario
        :apply="() => show({ ...styleVideo, width: 1080, height: 1920, isVertical: true }, answers)"
      />
      <ThemePair><ClipSettingsView /></ThemePair>
    </Variant>
    <Variant title="Backend not reachable (error)">
      <StoryScenario :apply="() => show(styleVideo, 'offline')" />
      <ThemePair><ClipSettingsView /></ThemePair>
    </Variant>
  </Story>
</template>
