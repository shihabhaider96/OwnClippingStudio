<script setup lang="ts">
defineProps<{
  /** What went wrong, in plain words. */
  title: string
  /** How to fix it or what to try next. */
  description: string
}>()
</script>

<template>
  <section class="error-state" role="alert">
    <h2 class="error-state__title">{{ title }}</h2>
    <p class="error-state__description">{{ description }}</p>
    <div v-if="$slots.default" class="error-state__actions"><slot /></div>
  </section>
</template>

<style scoped>
.error-state {
  display: grid;
  gap: var(--space-3);
  justify-items: start;
  padding: var(--space-6);
  border: var(--border-width) solid var(--color-danger);
  border-radius: var(--radius-md);
  background: var(--color-danger-soft);
}

.error-state__title {
  color: var(--color-text);
  font-size: var(--font-size-lg);
}

.error-state__description {
  color: var(--color-text);
}

.error-state__actions {
  display: flex;
  gap: var(--space-2);
}
</style>
