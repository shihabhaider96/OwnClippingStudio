<script setup lang="ts">
defineProps<{
  /** Option name, e.g. "Fit with blur". */
  title: string
  /** One helper line saying what the option does. */
  description: string
  /** Marks this card as the chosen one. */
  selected?: boolean
  /** Disables the card. */
  disabled?: boolean
}>()

defineEmits<{
  /** Fired when the card is activated by mouse, touch, Enter or Space. */
  (e: 'select'): void
}>()
</script>

<template>
  <button
    type="button"
    class="option-card"
    :class="{ 'option-card--selected': selected }"
    :aria-pressed="selected ? 'true' : 'false'"
    :disabled="disabled"
    @click="$emit('select')"
  >
    <span v-if="$slots.default" class="option-card__visual"><slot /></span>
    <span class="option-card__title">{{ title }}</span>
    <span class="option-card__description">{{ description }}</span>
  </button>
</template>

<style scoped>
.option-card {
  display: grid;
  align-content: start;
  gap: var(--space-1);
  padding: var(--space-4);
  border: var(--border-width-strong) solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text);
  font: inherit;
  text-align: start;
  cursor: pointer;
}

.option-card:hover:not(:disabled) {
  border-color: var(--color-border-strong);
}

.option-card--selected,
.option-card--selected:hover:not(:disabled) {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.option-card:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.option-card__visual {
  display: block;
  margin-bottom: var(--space-2);
}

.option-card__title {
  font-weight: var(--font-weight-semibold);
}

.option-card__description {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
