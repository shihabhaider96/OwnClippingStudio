<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { noCaptions, outdatedCaptions, writingCaptions, writtenCaptions } from '../captionFixtures'
import CaptionStatusPanel from './CaptionStatusPanel.vue'

const nothingDownloaded = { ...noCaptions, readyModels: [] }

const states = {
  'Nothing written yet': { captions: noCaptions, source: 'auto' },
  'First use (model download ahead)': {
    captions: nothingDownloaded,
    source: 'auto',
  },
  'Better model not downloaded yet': {
    captions: noCaptions,
    source: 'auto',
    quality: 'better',
  },
  'Downloading the model': {
    captions: {
      ...writingCaptions,
      progress: { stage: 'downloading_model', clipNumber: 1, clipCount: 2, percent: 42 },
    },
    source: 'auto',
  },
  'Waiting for other work': {
    captions: {
      ...writingCaptions,
      status: 'queued',
      progress: { stage: 'waiting', clipNumber: 1, clipCount: 2, percent: 0 },
    },
    source: 'auto',
  },
  Writing: { captions: writingCaptions, source: 'auto' },
  Ready: { captions: writtenCaptions, source: 'auto' },
  Outdated: { captions: outdatedCaptions, source: 'auto' },
  'No speech found': { captions: { ...noCaptions, status: 'done' }, source: 'auto' },
  Failed: { captions: { ...noCaptions, status: 'failed', error: 'no_internet' }, source: 'auto' },
  'Typed by hand': { captions: noCaptions, source: 'own' },
  Disabled: { captions: writtenCaptions, source: 'auto', disabled: true },
} as const
</script>

<template>
  <Story title="Features/Captions/CaptionStatusPanel">
    <Variant v-for="(state, name) in states" :key="name" :title="name">
      <ThemePair><CaptionStatusPanel quality="fast" v-bind="state" /></ThemePair>
    </Variant>
  </Story>
</template>
