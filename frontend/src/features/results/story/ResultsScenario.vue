<script setup lang="ts">
/**
 * Story helper: runs `apply` once while it is set up, to put the job store into one scenario
 * (processing, done, failed...) before the Results screen next to it is shown.
 */
const props = defineProps<{ apply: () => void }>()

props.apply()
</script>

<template>
  <span hidden />
</template>
