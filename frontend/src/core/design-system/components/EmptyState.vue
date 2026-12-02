<script setup lang="ts">
defineProps<{
  /** Short heading saying what this screen is. */
  title: string
  /** One calm line saying what will appear here or what to do. */
  description: string
}>()
</script>

<template>
  <section class="empty-state">
    <h2 class="empty-state__title">{{ title }}</h2>
    <p class="empty-state__description">{{ description }}</p>
    <slot />
  </section>
</template>

<style scoped>
.empty-state {
  display: grid;
  gap: var(--space-3);
  padding: var(--space-6);
  border: var(--border-width) dashed var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
}

.empty-state__title {
  font-size: var(--font-size-xl);
}

.empty-state__description {
  color: var(--color-text-muted);
}
</style>
