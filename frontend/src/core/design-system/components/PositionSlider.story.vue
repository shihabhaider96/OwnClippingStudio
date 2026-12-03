<script setup lang="ts">
import { ref } from 'vue'
import ThemePair from '../story/ThemePair.vue'
import PositionSlider from './PositionSlider.vue'

const value = ref(50)
</script>

<template>
  <Story title="Design system/PositionSlider">
    <Variant title="Default">
      <ThemePair>
        <PositionSlider
          v-model="value"
          label="Crop position"
          start-label="Left"
          end-label="Right"
          hint="Choose which part of the picture stays visible."
        />
      </ThemePair>
    </Variant>
    <Variant title="Disabled">
      <ThemePair>
        <PositionSlider
          v-model="value"
          label="Crop position"
          start-label="Left"
          end-label="Right"
          disabled
        />
      </ThemePair>
    </Variant>
  </Story>
</template>
