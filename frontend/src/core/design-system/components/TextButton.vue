<script setup lang="ts">
defineProps<{
  /** Disables the button and removes it from the tab order. */
  disabled?: boolean
  /** Uses the error color for destructive actions such as "Delete". */
  danger?: boolean
}>()

defineEmits<{
  /** Fired on click when the button is not disabled. */
  (e: 'click'): void
}>()
</script>

<template>
  <button
    type="button"
    class="text-button"
    :class="{ 'text-button--danger': danger }"
    :disabled="disabled"
    @click="$emit('click')"
  >
    <slot />
  </button>
</template>

<style scoped>
.text-button {
  min-height: var(--size-control);
  padding: 0 var(--space-3);
  border: 0;
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--color-primary);
  font: inherit;
  font-weight: var(--font-weight-semibold);
  cursor: pointer;
}

.text-button--danger {
  color: var(--color-danger);
}

.text-button:hover:not(:disabled) {
  background: var(--color-surface-muted);
}

.text-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
