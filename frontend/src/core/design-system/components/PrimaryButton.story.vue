<script setup lang="ts">
import PrimaryButton from './PrimaryButton.vue'
</script>

<template>
  <Story title="Design system/PrimaryButton">
    <Variant title="Default">
      <PrimaryButton>Label</PrimaryButton>
    </Variant>
    <Variant title="Disabled">
      <PrimaryButton disabled>Label</PrimaryButton>
    </Variant>
    <Variant title="Loading">
      <PrimaryButton loading>Label</PrimaryButton>
    </Variant>
  </Story>
</template>
