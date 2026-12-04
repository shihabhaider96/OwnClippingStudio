<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import CaptionLineItem from './CaptionLineItem.vue'

const base = { timeLabel: '0:00:05', text: 'Welcome back to the channel.' }

const states = {
  Default: base,
  Selected: { ...base, selected: true },
  'Urdu (right to left)': { ...base, text: 'یہ ہماری نئی ویڈیو ہے۔' },
  Hindi: { ...base, text: 'यह हमारी नई वीडियो है।' },
  Disabled: { ...base, disabled: true },
} as const
</script>

<template>
  <Story title="Features/Captions/CaptionLineItem">
    <Variant v-for="(state, name) in states" :key="name" :title="name">
      <ThemePair><CaptionLineItem v-bind="state" /></ThemePair>
    </Variant>
  </Story>
</template>
