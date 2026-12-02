<script setup lang="ts">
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
    <Variant title="First step">
      <StepIndicator :steps="steps" :current-index="0" />
    </Variant>
    <Variant title="Middle step">
      <StepIndicator :steps="steps" :current-index="2" />
    </Variant>
    <Variant title="Last step">
      <StepIndicator :steps="steps" :current-index="3" />
    </Variant>
  </Story>
</template>
