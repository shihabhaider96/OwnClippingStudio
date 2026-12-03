<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import StepIndicator from './StepIndicator.vue'

const steps = [
  { key: 'source', label: 'Source' },
  { key: 'clips', label: 'Clips' },
  { key: 'style', label: 'Style' },
  { key: 'results', label: 'Results' },
]
</script>

<template>
  <Story title="Design system/StepIndicator">
    <Variant title="First step"
      ><ThemePair><StepIndicator :steps="steps" :current-index="0" /></ThemePair
    ></Variant>
    <Variant title="Middle step"
      ><ThemePair><StepIndicator :steps="steps" :current-index="2" /></ThemePair
    ></Variant>
    <Variant title="Last step"
      ><ThemePair><StepIndicator :steps="steps" :current-index="3" /></ThemePair
    ></Variant>
  </Story>
</template>
