<script setup lang="ts">
import { useId } from 'vue'

const props = defineProps<{
  /** Visible label, e.g. "Crop position". */
  label: string
  /** Current value from 0 to 100. */
  modelValue: number
  /** Word under the left end, e.g. "Left". */
  startLabel: string
  /** Word under the right end, e.g. "Right". */
  endLabel: string
  /** Spoken value, e.g. "50 percent from the left"; the bare number is read when omitted. */
  valueText?: string
  /** One helper line under the slider. */
  hint?: string
  /** Disables the slider. */
  disabled?: boolean
}>()

const emit = defineEmits<{
  /** Fired with the new value (a whole number from 0 to 100) while the thumb moves. */
  (e: 'update:modelValue', value: number): void
}>()

const id = useId()

/** Reads the native input and reports it as a number. */
function onInput(event: Event): void {
  emit('update:modelValue', Number((event.target as HTMLInputElement).value))
}
</script>

<template>
  <div class="position-slider">
    <label class="position-slider__label" :for="id">{{ label }}</label>
    <input
      :id="id"
      class="position-slider__input"
      type="range"
      min="0"
      max="100"
      step="1"
      :value="props.modelValue"
      :disabled="disabled"
      :aria-valuetext="valueText"
      :aria-describedby="hint ? `${id}-hint` : undefined"
      @input="onInput"
    />
    <p class="position-slider__ends" aria-hidden="true">
      <span>{{ startLabel }}</span>
      <span>{{ endLabel }}</span>
    </p>
    <p v-if="hint" :id="`${id}-hint`" class="position-slider__hint">{{ hint }}</p>
  </div>
</template>

<style scoped>
.position-slider {
  display: grid;
  gap: var(--space-1);
}

.position-slider__label {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
}

.position-slider__input {
  width: 100%;
  height: var(--size-thumb);
  margin: 0;
  background: transparent;
  appearance: none;
  cursor: pointer;
}

.position-slider__input::-webkit-slider-runnable-track {
  height: var(--size-track);
  border: var(--border-width) solid var(--color-border-strong);
  border-radius: var(--radius-pill);
  background: var(--color-surface-muted);
}

.position-slider__input::-moz-range-track {
  height: var(--size-track);
  border: var(--border-width) solid var(--color-border-strong);
  border-radius: var(--radius-pill);
  background: var(--color-surface-muted);
}

.position-slider__input::-webkit-slider-thumb {
  width: var(--size-thumb);
  height: var(--size-thumb);
  margin-top: calc((var(--size-track) - var(--size-thumb)) / 2 - var(--border-width));
  border: var(--border-width-strong) solid var(--color-surface);
  border-radius: var(--radius-pill);
  background: var(--color-primary);
  box-shadow: var(--shadow-sm);
  appearance: none;
}

.position-slider__input::-moz-range-thumb {
  width: var(--size-thumb);
  height: var(--size-thumb);
  box-sizing: border-box;
  border: var(--border-width-strong) solid var(--color-surface);
  border-radius: var(--radius-pill);
  background: var(--color-primary);
  box-shadow: var(--shadow-sm);
}

.position-slider__input:focus-visible {
  outline: none;
}

.position-slider__input:focus-visible::-webkit-slider-thumb {
  outline: var(--focus-ring-width) solid var(--color-focus);
  outline-offset: var(--focus-ring-offset);
}

.position-slider__input:focus-visible::-moz-range-thumb {
  outline: var(--focus-ring-width) solid var(--color-focus);
  outline-offset: var(--focus-ring-offset);
}

.position-slider__input:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.position-slider__ends {
  display: flex;
  justify-content: space-between;
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.position-slider__hint {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
