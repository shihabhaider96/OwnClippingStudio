<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import LoadingState from './LoadingState.vue'
</script>

<template>
  <Story title="Design system/LoadingState">
    <Variant title="Default"
      ><ThemePair><LoadingState label="Reading video details…" /></ThemePair
    ></Variant>
  </Story>
</template>
