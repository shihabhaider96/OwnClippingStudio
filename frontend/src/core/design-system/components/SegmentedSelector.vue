<script setup lang="ts" generic="T extends string | number">
import { type RadioOption, useRadioGroup } from '../useRadioGroup'

const props = defineProps<{
  /** Accessible name of the whole group, e.g. "Mode". */
  label: string
  /** The segments, in order (keep it to 2-4 short labels). */
  options: RadioOption<T>[]
  /** The chosen value. */
  modelValue?: T
  /** Disables every segment. */
  disabled?: boolean
}>()

const emit = defineEmits<{
  /** Fired with the value of the segment the person chose. */
  (e: 'update:modelValue', value: T): void
}>()

const { tabIndexFor, onKeydown } = useRadioGroup(
  () => props.options,
  () => props.modelValue,
  (value) => emit('update:modelValue', value),
)
</script>

<template>
  <div class="segmented" role="radiogroup" :aria-label="label">
    <button
      v-for="(option, index) in options"
      :key="option.value"
      type="button"
      role="radio"
      class="segment"
      :class="{ 'segment--selected': option.value === modelValue }"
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
.segmented {
  display: inline-flex;
  padding: var(--space-1);
  border-radius: var(--radius-md);
  background: var(--color-surface-muted);
}

.segment {
  min-height: var(--size-control-sm);
  padding: 0 var(--space-4);
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--color-text-muted);
  font: inherit;
  cursor: pointer;
}

.segment--selected {
  background: var(--color-surface);
  color: var(--color-text);
  font-weight: var(--font-weight-semibold);
  box-shadow: var(--shadow-sm);
}

.segment:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
