<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import TextButton from './TextButton.vue'
</script>

<template>
  <Story title="Design system/TextButton">
    <Variant title="Default"
      ><ThemePair><TextButton>Open folder</TextButton></ThemePair></Variant
    >
    <Variant title="Danger"
      ><ThemePair><TextButton danger>Delete clip</TextButton></ThemePair></Variant
    >
    <Variant title="Disabled"
      ><ThemePair><TextButton disabled>Open folder</TextButton></ThemePair></Variant
    >
  </Story>
</template>
