<script setup lang="ts">
import { ref } from 'vue'
import ThemePair from '../story/ThemePair.vue'
import TimeInput from './TimeInput.vue'

const seconds = ref(90)
</script>

<template>
  <Story title="Design system/TimeInput">
    <Variant title="Default"
      ><ThemePair><TimeInput v-model="seconds" label="Start" :max="3600" /></ThemePair
    ></Variant>
    <Variant title="Disabled"
      ><ThemePair><TimeInput v-model="seconds" label="Start" disabled /></ThemePair
    ></Variant>
    <Variant title="Error from parent"
      ><ThemePair
        ><TimeInput v-model="seconds" label="End" error="End must be after the start." /></ThemePair
    ></Variant>
  </Story>
</template>
