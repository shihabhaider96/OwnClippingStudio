<script setup lang="ts">
defineProps<{
  /** Disables the button and removes it from the tab order. */
  disabled?: boolean
}>()

defineEmits<{
  /** Fired on click when the button is not disabled. */
  (e: 'click'): void
}>()
</script>

<template>
  <button type="button" class="secondary-button" :disabled="disabled" @click="$emit('click')">
    <slot />
  </button>
</template>

<style scoped>
.secondary-button {
  min-height: var(--size-control);
  padding: 0 var(--space-5);
  border: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text);
  font: inherit;
  font-weight: var(--font-weight-semibold);
  cursor: pointer;
}

.secondary-button:hover:not(:disabled) {
  background: var(--color-surface-muted);
}

.secondary-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
