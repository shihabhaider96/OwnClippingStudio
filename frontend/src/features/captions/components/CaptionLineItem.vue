<script setup lang="ts">
defineProps<{
  /** When the line appears, e.g. "0:00:05". */
  timeLabel: string
  /** The words of the line. */
  text: string
  /** Marks the line being edited. */
  selected?: boolean
  /** Disables the row. */
  disabled?: boolean
}>()

defineEmits<{
  /** The line was chosen for editing. */
  (e: 'select'): void
}>()
</script>

<template>
  <button
    type="button"
    class="caption-line"
    :class="{ 'caption-line--selected': selected }"
    :aria-pressed="selected ? 'true' : 'false'"
    :disabled="disabled"
    @click="$emit('select')"
  >
    <span class="caption-line__time">{{ timeLabel }}</span>
    <!-- `auto`: an Urdu line reads right to left, an English one left to right. -->
    <span class="caption-line__text" dir="auto">{{ text }}</span>
  </button>
</template>

<style scoped>
.caption-line {
  display: grid;
  grid-template-columns: auto 1fr;
  align-items: baseline;
  gap: var(--space-3);
  inline-size: 100%;
  min-height: var(--size-control);
  padding: var(--space-2) var(--space-3);
  border: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text);
  font: inherit;
  text-align: start;
  cursor: pointer;
}

.caption-line:hover:not(:disabled) {
  background: var(--color-surface-muted);
}

.caption-line--selected,
.caption-line--selected:hover:not(:disabled) {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.caption-line:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.caption-line__time {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
  font-variant-numeric: tabular-nums;
}
</style>
