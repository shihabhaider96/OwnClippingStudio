<script setup lang="ts">
defineProps<{
  /** Accessible name; also shown as the tooltip. Icon-only buttons must always have one. */
  label: string
  /** Disables the button and removes it from the tab order. */
  disabled?: boolean
}>()

defineEmits<{
  /** Fired on click when the button is not disabled. */
  (e: 'click'): void
}>()
</script>

<template>
  <button
    type="button"
    class="icon-button"
    :aria-label="label"
    :title="label"
    :disabled="disabled"
    @click="$emit('click')"
  >
    <slot />
  </button>
</template>

<style scoped>
.icon-button {
  display: inline-grid;
  place-items: center;
  width: var(--size-control);
  height: var(--size-control);
  padding: 0;
  border: 0;
  border-radius: var(--radius-pill);
  background: transparent;
  color: var(--color-text);
  cursor: pointer;
}

.icon-button:hover:not(:disabled) {
  background: var(--color-surface-muted);
}

.icon-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.icon-button :slotted(svg) {
  width: var(--size-icon);
  height: var(--size-icon);
}
</style>
