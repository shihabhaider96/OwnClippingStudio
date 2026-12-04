<script setup lang="ts">
import { DEFAULT_CAPTION_SETTINGS } from '@/core/api/captionClient'
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { noCaptions, writingCaptions, writtenCaptions } from '../captionFixtures'
import CaptionSection from './CaptionSection.vue'

const on = { ...DEFAULT_CAPTION_SETTINGS, template: 'classic' } as const

const states = {
  Off: { settings: DEFAULT_CAPTION_SETTINGS, captions: noCaptions },
  'On, written': { settings: on, captions: writtenCaptions },
  'Word highlight': { settings: { ...on, template: 'word_highlight' }, captions: writtenCaptions },
  'Typed by hand': { settings: { ...on, source: 'own' }, captions: noCaptions },
  Writing: { settings: on, captions: writingCaptions },
  Error: { settings: on, captions: noCaptions, error: 'backend_unreachable' },
  Disabled: { settings: on, captions: null, disabled: true },
} as const
</script>

<template>
  <Story title="Features/Captions/CaptionSection">
    <Variant v-for="(state, name) in states" :key="name" :title="name">
      <ThemePair><CaptionSection v-bind="state" /></ThemePair>
    </Variant>
  </Story>
</template>
