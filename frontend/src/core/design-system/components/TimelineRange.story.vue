<script setup lang="ts">
import { ref } from 'vue'
import ThemePair from '../story/ThemePair.vue'
import TimelineRange from './TimelineRange.vue'

const start = ref(300)
const end = ref(390)
</script>

<template>
  <Story title="Design system/TimelineRange">
    <Variant title="Default (drag or use arrow keys)">
      <ThemePair
        ><TimelineRange v-model:start="start" v-model:end="end" label="Clip range" :duration="3600"
      /></ThemePair>
    </Variant>
    <Variant title="Disabled">
      <ThemePair
        ><TimelineRange
          v-model:start="start"
          v-model:end="end"
          label="Clip range"
          :duration="3600"
          disabled
      /></ThemePair>
    </Variant>
  </Story>
</template>
