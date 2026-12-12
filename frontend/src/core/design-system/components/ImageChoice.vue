<script setup lang="ts">
import { type RadioOption, useRadioGroup } from '../useRadioGroup'

/** A picture that can be chosen; `label` is its accessible name. */
export interface ImageOption extends RadioOption<number> {
  src: string
}

const props = defineProps<{
  /** Accessible name of the whole group, e.g. "Picture". */
  label: string
  options: ImageOption[]
  /** The chosen value. */
  modelValue?: number
  disabled?: boolean
}>()

const emit = defineEmits<{
  /** Fired with the value of the picture the person chose. */
  (e: 'update:modelValue', value: number): void
}>()

const { tabIndexFor, onKeydown } = useRadioGroup(
  () => props.options,
  () => props.modelValue,
  (value) => emit('update:modelValue', value),
)
</script>

<template>
  <div class="image-choice" role="radiogroup" :aria-label="label">
    <button
      v-for="(option, index) in options"
      :key="option.value"
      type="button"
      role="radio"
      class="image-choice__item"
      :class="{ 'image-choice__item--selected': option.value === modelValue }"
      :aria-checked="option.value === modelValue"
      :aria-label="option.label"
      :tabindex="tabIndexFor(index)"
      :disabled="disabled || option.disabled"
      @click="emit('update:modelValue', option.value)"
      @keydown="onKeydown($event, index)"
    >
      <img class="image-choice__image" :src="option.src" alt="" />
    </button>
  </div>
</template>

<style scoped>
.image-choice {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-2);
}

.image-choice__item {
  padding: var(--space-1);
  border: var(--border-width-strong) solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  cursor: pointer;
}

.image-choice__item--selected {
  border-color: var(--color-primary);
  background: var(--color-primary);
}

.image-choice__item:focus-visible {
  outline: var(--focus-ring-width) solid var(--color-focus);
  outline-offset: var(--focus-ring-offset);
}

.image-choice__item:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.image-choice__image {
  display: block;
  inline-size: 100%;
  aspect-ratio: 9 / 16;
  object-fit: cover;
  border-radius: var(--radius-sm);
  background: var(--color-surface-muted);
}
</style>
