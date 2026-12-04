<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { emptyClips, writtenCaptions } from '../captionFixtures'
import CaptionEditorPanel from './CaptionEditorPanel.vue'

/** Stories change nothing; the change just "works". */
const save = () => Promise.resolve(true)

const states = {
  'Two clips': { clips: writtenCaptions.clips },
  'Empty clip': { clips: emptyClips },
  Error: { clips: writtenCaptions.clips, error: 'captions_outdated' },
} as const
</script>

<template>
  <Story title="Features/Captions/CaptionEditorPanel">
    <Variant v-for="(state, name) in states" :key="name" :title="name">
      <ThemePair v-slot="{ theme }">
        <CaptionEditorPanel :title-id="`captions-${theme}`" :save="save" v-bind="state" />
      </ThemePair>
    </Variant>
  </Story>
</template>
