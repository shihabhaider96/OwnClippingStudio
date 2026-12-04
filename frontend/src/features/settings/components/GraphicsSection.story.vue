<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { sampleGraphics } from '../storageFixtures'
import GraphicsSection from './GraphicsSection.vue'

const oldDriver = {
  ...sampleGraphics,
  export: { available: false, reason: 'driver_too_old' as const },
}
const checking = {
  ...sampleGraphics,
  export: { available: false, reason: 'checking' as const },
  captions: { available: false, reason: 'checking' as const },
}
const noCard = {
  enabled: true,
  gpu: null,
  export: { available: false, reason: 'no_gpu' as const },
  captions: { available: false, reason: 'no_gpu' as const },
}
</script>

<template>
  <Story title="Features/Settings/GraphicsSection">
    <Variant title="Default">
      <ThemePair><GraphicsSection :graphics="sampleGraphics" /></ThemePair>
    </Variant>
    <Variant title="Switched off">
      <ThemePair><GraphicsSection :graphics="{ ...sampleGraphics, enabled: false }" /></ThemePair>
    </Variant>
    <Variant title="Checking (loading)">
      <ThemePair><GraphicsSection :graphics="checking" /></ThemePair>
    </Variant>
    <Variant title="Reading (loading)">
      <ThemePair><GraphicsSection :graphics="null" /></ThemePair>
    </Variant>
    <Variant title="Driver too old for export">
      <ThemePair><GraphicsSection :graphics="oldDriver" /></ThemePair>
    </Variant>
    <Variant title="No graphics card">
      <ThemePair><GraphicsSection :graphics="noCard" /></ThemePair>
    </Variant>
    <Variant title="Backend not reachable (error)">
      <ThemePair><GraphicsSection :graphics="null" error="backend_unreachable" /></ThemePair>
    </Variant>
  </Story>
</template>
