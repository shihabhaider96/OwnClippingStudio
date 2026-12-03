<script setup lang="ts">
defineProps<{
  /** Adds a shadow to lift the card above the page (use sparingly, e.g. for the preview). */
  elevated?: boolean
}>()
</script>

<template>
  <section class="app-card" :class="{ 'app-card--elevated': elevated }">
    <slot />
  </section>
</template>

<style scoped>
.app-card {
  display: grid;
  gap: var(--space-4);
  padding: var(--space-5);
  border: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
}

.app-card--elevated {
  box-shadow: var(--shadow-md);
}
</style>
