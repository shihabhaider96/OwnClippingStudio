<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { storySentences } from '../momentFixtures'
import MomentAdjuster from './MomentAdjuster.vue'
</script>

<template>
  <Story title="Features/Moments/MomentAdjuster">
    <Variant title="Default">
      <ThemePair><MomentAdjuster :sentences="storySentences" :first="9" :last="12" /></ThemePair>
    </Variant>
    <Variant title="Disabled">
      <ThemePair>
        <MomentAdjuster :sentences="storySentences" :first="9" :last="12" disabled />
      </ThemePair>
    </Variant>
  </Story>
</template>
