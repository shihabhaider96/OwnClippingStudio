<script setup lang="ts">
/**
 * Story helper: shows the same content in the light and the dark theme side by side, so every
 * state can be checked in both themes without switching the Histoire toolbar. The slot receives
 * `theme` so stories with their own state (dialogs) can keep one copy per theme.
 */
defineSlots<{ default(props: { theme: 'light' | 'dark' }): unknown }>()
</script>

<template>
  <div class="theme-pair">
    <div class="light theme-pair__panel"><slot theme="light" /></div>
    <div class="dark theme-pair__panel"><slot theme="dark" /></div>
  </div>
</template>

<style scoped>
.theme-pair {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(20rem, 1fr));
}

.theme-pair__panel {
  padding: var(--space-5);
  background: var(--color-bg);
  color: var(--color-text);
}
</style>
