<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { storyMoment, tipMoment } from '../momentFixtures'
import MomentHooksSection from './MomentHooksSection.vue'

const hooks = [tipMoment, storyMoment]
</script>

<template>
  <Story title="Features/Moments/MomentHooksSection">
    <Variant title="AI hook text on">
      <ThemePair><MomentHooksSection ai-hook :cold-open="false" :hooks="hooks" /></ThemePair>
    </Variant>
    <Variant title="Both off">
      <ThemePair>
        <MomentHooksSection :ai-hook="false" :cold-open="false" :hooks="hooks" />
      </ThemePair>
    </Variant>
    <Variant title="Disabled">
      <ThemePair><MomentHooksSection ai-hook cold-open :hooks="hooks" disabled /></ThemePair>
    </Variant>
  </Story>
</template>
