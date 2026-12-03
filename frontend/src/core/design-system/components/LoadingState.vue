<script setup lang="ts">
defineProps<{
  /** What is loading, e.g. "Reading video details…". */
  label: string
}>()
</script>

<template>
  <div class="loading-state" role="status">
    <span class="loading-state__spinner" aria-hidden="true" />
    <p class="loading-state__label">{{ label }}</p>
  </div>
</template>

<style scoped>
.loading-state {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-3);
  padding: var(--space-6);
  color: var(--color-text-muted);
}

.loading-state__spinner {
  width: var(--size-spinner);
  height: var(--size-spinner);
  border: var(--border-width-strong) solid var(--color-border-strong);
  border-top-color: var(--color-primary);
  border-radius: var(--radius-pill);
  animation: loading-state-spin var(--duration-spin) linear infinite;
}

@keyframes loading-state-spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
