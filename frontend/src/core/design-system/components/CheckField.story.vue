<script setup lang="ts">
import { ref } from 'vue'
import ThemePair from '../story/ThemePair.vue'
import CheckField from './CheckField.vue'

const ticked = ref(true)
</script>

<template>
  <Story title="Design system/CheckField">
    <Variant title="Default">
      <ThemePair><CheckField v-model="ticked" label="Use this moment" /></ThemePair>
    </Variant>
    <Variant title="Name for screen readers only">
      <ThemePair><CheckField v-model="ticked" label="Use this moment" hide-label /></ThemePair>
    </Variant>
    <Variant title="Disabled">
      <ThemePair><CheckField v-model="ticked" label="Use this moment" disabled /></ThemePair>
    </Variant>
  </Story>
</template>
