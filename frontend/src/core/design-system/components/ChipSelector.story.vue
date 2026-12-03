<script setup lang="ts">
import { ref } from 'vue'
import ThemePair from '../story/ThemePair.vue'
import ChipSelector from './ChipSelector.vue'

const options = [15, 30, 45, 60, 90].map((value) => ({ value, label: `${value}s` }))
const withDisabled = [...options, { value: 0, label: 'Custom', disabled: true }]
const length = ref(30)
</script>

<template>
  <Story title="Design system/ChipSelector">
    <Variant title="Default"
      ><ThemePair
        ><ChipSelector v-model="length" label="Clip length" :options="options" /></ThemePair
    ></Variant>
    <Variant title="Nothing chosen"
      ><ThemePair><ChipSelector label="Clip length" :options="options" /></ThemePair
    ></Variant>
    <Variant title="One option disabled"
      ><ThemePair
        ><ChipSelector v-model="length" label="Clip length" :options="withDisabled" /></ThemePair
    ></Variant>
    <Variant title="Disabled"
      ><ThemePair
        ><ChipSelector
          v-model="length"
          label="Clip length"
          :options="options"
          disabled /></ThemePair
    ></Variant>
  </Story>
</template>
