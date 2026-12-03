<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import SecondaryButton from './SecondaryButton.vue'
</script>

<template>
  <Story title="Design system/SecondaryButton">
    <Variant title="Default"
      ><ThemePair><SecondaryButton>Back</SecondaryButton></ThemePair></Variant
    >
    <Variant title="Disabled"
      ><ThemePair><SecondaryButton disabled>Back</SecondaryButton></ThemePair></Variant
    >
  </Story>
</template>
