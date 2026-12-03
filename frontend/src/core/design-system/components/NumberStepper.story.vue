<script setup lang="ts">
import { ref } from 'vue'
import ThemePair from '../story/ThemePair.vue'
import NumberStepper from './NumberStepper.vue'

const count = ref(5)
const atMin = ref(2)
</script>

<template>
  <Story title="Design system/NumberStepper">
    <Variant title="Default"
      ><ThemePair
        ><NumberStepper
          v-model="count"
          label="Number of clips"
          :min="2"
          :max="20"
          hint="Between 2 and 20." /></ThemePair
    ></Variant>
    <Variant title="At minimum"
      ><ThemePair
        ><NumberStepper v-model="atMin" label="Number of clips" :min="2" :max="20" /></ThemePair
    ></Variant>
    <Variant title="Disabled"
      ><ThemePair
        ><NumberStepper
          v-model="count"
          label="Number of clips"
          :min="2"
          :max="20"
          disabled /></ThemePair
    ></Variant>
  </Story>
</template>
