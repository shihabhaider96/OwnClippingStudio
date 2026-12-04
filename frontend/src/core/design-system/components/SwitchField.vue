<script setup lang="ts">
import { useId } from 'vue'

defineProps<{
  /** What the switch controls, e.g. "Keep downloaded videos". */
  label: string
  /** One helper line under the label saying what it does. */
  hint?: string
  /** Disables the switch (for example while it is being saved). */
  disabled?: boolean
}>()

/** True when the switch is on. */
const model = defineModel<boolean>({ required: true })

const labelId = useId()
const hintId = useId()
</script>

<template>
  <label class="switch-field" :class="{ 'switch-field--disabled': disabled }">
    <span class="switch-field__text">
      <span :id="labelId" class="switch-field__label">{{ label }}</span>
      <span v-if="hint" :id="hintId" class="switch-field__hint">{{ hint }}</span>
    </span>
    <input
      v-model="model"
      class="switch-field__input"
      type="checkbox"
      role="switch"
      :disabled="disabled"
      :aria-labelledby="labelId"
      :aria-describedby="hint ? hintId : undefined"
    />
    <span class="switch-field__track" aria-hidden="true"><span class="switch-field__knob" /></span>
  </label>
</template>

<style scoped>
.switch-field {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  min-height: var(--size-control);
  cursor: pointer;
}

.switch-field--disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.switch-field__text {
  display: grid;
  gap: var(--space-1);
}

.switch-field__label {
  font-weight: var(--font-weight-semibold);
}

.switch-field__hint {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

/* The real checkbox stays in the page (keyboard, screen readers) but is drawn by the track. */
.switch-field__input {
  position: absolute;
  inset-inline-end: 0;
  inline-size: var(--size-switch-width);
  block-size: var(--size-switch-height);
  margin: 0;
  opacity: 0;
  cursor: inherit;
}

.switch-field__track {
  flex: none;
  display: inline-flex;
  align-items: center;
  inline-size: var(--size-switch-width);
  block-size: var(--size-switch-height);
  padding: var(--space-1);
  border: var(--border-width-strong) solid var(--color-border-strong);
  border-radius: var(--radius-pill);
  background: var(--color-surface);
  transition: background-color var(--duration-fast) linear;
}

.switch-field__knob {
  inline-size: var(--size-switch-knob);
  block-size: var(--size-switch-knob);
  border-radius: var(--radius-pill);
  background: var(--color-border-strong);
  transition: transform var(--duration-fast) linear;
}

.switch-field__input:checked ~ .switch-field__track {
  border-color: var(--color-primary);
  background: var(--color-primary);
}

.switch-field__input:checked ~ .switch-field__track .switch-field__knob {
  background: var(--color-on-primary);
  transform: translateX(
    calc(
      var(--size-switch-width) - var(--size-switch-knob) - var(--space-2) -
        var(--border-width-strong) * 2
    )
  );
}

.switch-field__input:focus-visible ~ .switch-field__track {
  outline: var(--focus-ring-width) solid var(--color-focus);
  outline-offset: var(--focus-ring-offset);
}
</style>
