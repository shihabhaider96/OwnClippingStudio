<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import StylePreviewPanel from './StylePreviewPanel.vue'

const base = {
  part: 'intro',
  src: null,
  phase: 'idle',
  hasTemplate: true,
  vertical: true,
  follows: false,
} as const

const states = {
  'No template': { ...base, hasTemplate: false },
  Preparing: { ...base, phase: 'preparing' },
  'Waiting for a job': { ...base, phase: 'waiting' },
  'Ready (video)': { ...base, src: '/api/style/preview/example/file' },
  'Updating, last video stays': {
    ...base,
    src: '/api/style/preview/example/file',
    phase: 'preparing',
  },
  Failed: { ...base, phase: 'failed' },
  'Original format': { ...base, part: 'outro', vertical: false },
  'Follow the person': { ...base, follows: true },
  'Captions on': { ...base, part: 'captions', captions: true },
} as const
</script>

<template>
  <Story title="Features/Style/StylePreviewPanel">
    <Variant v-for="(state, name) in states" :key="name" :title="name">
      <ThemePair><StylePreviewPanel v-bind="state" /></ThemePair>
    </Variant>
  </Story>
</template>
