<script setup lang="ts">
defineProps<{
  /** Disables the button and removes it from the tab order. */
  disabled?: boolean
  /** Shows the busy state; the button ignores clicks while loading. */
  loading?: boolean
}>()

defineEmits<{
  /** Fired on click when the button is neither disabled nor loading. */
  (e: 'click'): void
}>()
</script>

<template>
  <button
    type="button"
    class="primary-button"
    :disabled="disabled || loading"
    :aria-busy="loading ? 'true' : undefined"
    @click="$emit('click')"
  >
    <slot />
  </button>
</template>

<style scoped>
.primary-button {
  min-height: var(--size-control);
  padding: 0 var(--space-5);
  border: 0;
  border-radius: var(--radius-md);
  background: var(--color-primary);
  color: var(--color-on-primary);
  font: inherit;
  font-weight: var(--font-weight-semibold);
  cursor: pointer;
}

.primary-button:hover:not(:disabled) {
  background: var(--color-primary-hover);
}

.primary-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.primary-button[aria-busy='true'] {
  cursor: progress;
}
</style>
