<script setup lang="ts">
import SecondaryButton from './SecondaryButton.vue'
</script>

<template>
  <Story title="Design system/SecondaryButton">
    <Variant title="Default">
      <SecondaryButton>Label</SecondaryButton>
    </Variant>
    <Variant title="Disabled">
      <SecondaryButton disabled>Label</SecondaryButton>
    </Variant>
  </Story>
</template>
