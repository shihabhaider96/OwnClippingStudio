<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import PrimaryButton from './PrimaryButton.vue'
</script>

<template>
  <Story title="Design system/PrimaryButton">
    <Variant title="Default"
      ><ThemePair><PrimaryButton>Continue</PrimaryButton></ThemePair></Variant
    >
    <Variant title="Disabled"
      ><ThemePair><PrimaryButton disabled>Continue</PrimaryButton></ThemePair></Variant
    >
    <Variant title="Loading"
      ><ThemePair><PrimaryButton loading>Working</PrimaryButton></ThemePair></Variant
    >
  </Story>
</template>
