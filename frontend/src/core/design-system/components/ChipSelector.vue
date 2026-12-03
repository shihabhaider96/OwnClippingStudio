<script setup lang="ts" generic="T extends string | number">
import { type RadioOption, useRadioGroup } from '../useRadioGroup'

const props = defineProps<{
  /** Accessible name of the whole group, e.g. "Clip length". */
  label: string
  /** The chips, in order. */
  options: RadioOption<T>[]
  /** The chosen value; no chip is chosen when it matches no option. */
  modelValue?: T
  /** Disables every chip. */
  disabled?: boolean
}>()

const emit = defineEmits<{
  /** Fired with the value of the chip the person chose. */
  (e: 'update:modelValue', value: T): void
}>()

const { tabIndexFor, onKeydown } = useRadioGroup(
  () => props.options,
  () => props.modelValue,
  (value) => emit('update:modelValue', value),
)
</script>

<template>
  <div class="chip-selector" role="radiogroup" :aria-label="label">
    <button
      v-for="(option, index) in options"
      :key="option.value"
      type="button"
      role="radio"
      class="chip"
      :class="{ 'chip--selected': option.value === modelValue }"
      :aria-checked="option.value === modelValue"
      :tabindex="tabIndexFor(index)"
      :disabled="disabled || option.disabled"
      @click="emit('update:modelValue', option.value)"
      @keydown="onKeydown($event, index)"
    >
      {{ option.label }}
    </button>
  </div>
</template>

<style scoped>
.chip-selector {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.chip {
  min-height: var(--size-control);
  padding: 0 var(--space-4);
  border: var(--border-width) solid var(--color-border-strong);
  border-radius: var(--radius-pill);
  background: var(--color-surface);
  color: var(--color-text);
  font: inherit;
  cursor: pointer;
}

.chip:hover:not(:disabled) {
  background: var(--color-surface-muted);
}

.chip--selected,
.chip--selected:hover:not(:disabled) {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
  font-weight: var(--font-weight-semibold);
}

.chip:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
