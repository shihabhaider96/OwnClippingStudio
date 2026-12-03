<script setup lang="ts">
import { ref } from 'vue'
import ThemePair from '../story/ThemePair.vue'
import SegmentedSelector from './SegmentedSelector.vue'

const options = [
  { value: 'auto', label: 'Auto split' },
  { value: 'manual', label: 'Manual' },
]
const mode = ref('auto')
</script>

<template>
  <Story title="Design system/SegmentedSelector">
    <Variant title="Default"
      ><ThemePair><SegmentedSelector v-model="mode" label="Mode" :options="options" /></ThemePair
    ></Variant>
    <Variant title="Disabled"
      ><ThemePair
        ><SegmentedSelector v-model="mode" label="Mode" :options="options" disabled /></ThemePair
    ></Variant>
  </Story>
</template>
