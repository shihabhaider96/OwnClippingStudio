<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { clamp } from '@/core/utils/range'
import IconButton from './IconButton.vue'

const props = withDefaults(
  defineProps<{
    /** Visible label, e.g. "Number of clips". */
    label: string
    /** Current value. */
    modelValue: number
    /** Smallest allowed value. */
    min: number
    /** Largest allowed value. */
    max: number
    /** How much the buttons and arrow keys change the value. */
    step?: number
    /** One helper line under the stepper. */
    hint?: string
    /** Disables the stepper. */
    disabled?: boolean
  }>(),
  { step: 1, hint: undefined, disabled: false },
)

const emit = defineEmits<{
  /** Fired with the new value, always inside [min, max]. */
  (e: 'update:modelValue', value: number): void
}>()

const { t } = useI18n()
const id = useId()
const hintId = `${id}-hint`

/** Text typed into the input; turned into a number when committed. */
const draft = ref(String(props.modelValue))

const atMin = computed(() => props.modelValue <= props.min)
const atMax = computed(() => props.modelValue >= props.max)

// Keep the text in sync when the value changes from outside.
watch(
  () => props.modelValue,
  (value) => {
    draft.value = String(value)
  },
)

/** Emits `value` limited to [min, max] when it differs from the current value. */
function setValue(value: number): void {
  const next = clamp(value, props.min, props.max)
  if (next !== props.modelValue) emit('update:modelValue', next)
  draft.value = String(next)
}

/** Moves the value by `direction` steps (-1 or 1). */
function nudge(direction: -1 | 1): void {
  setValue(props.modelValue + direction * props.step)
}

/** Applies the typed text; text that is not a whole number reverts to the current value. */
function commit(): void {
  const typed = Number(draft.value)
  if (draft.value.trim() === '' || !Number.isInteger(typed)) {
    draft.value = String(props.modelValue)
    return
  }
  setValue(typed)
}
</script>

<template>
  <div class="number-stepper">
    <label class="number-stepper__label" :for="id">{{ label }}</label>
    <div class="number-stepper__control">
      <IconButton
        :label="t('numberStepper.decrease', { label })"
        :disabled="disabled || atMin"
        @click="nudge(-1)"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
          <path d="M5 12h14" />
        </svg>
      </IconButton>
      <input
        :id="id"
        v-model="draft"
        class="number-stepper__input"
        type="text"
        inputmode="numeric"
        :disabled="disabled"
        :aria-describedby="hint ? hintId : undefined"
        @blur="commit"
        @keydown.enter="commit"
        @keydown.up.prevent="nudge(1)"
        @keydown.down.prevent="nudge(-1)"
      />
      <IconButton
        :label="t('numberStepper.increase', { label })"
        :disabled="disabled || atMax"
        @click="nudge(1)"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
          <path d="M5 12h14M12 5v14" />
        </svg>
      </IconButton>
    </div>
    <p v-if="hint" :id="hintId" class="number-stepper__hint">{{ hint }}</p>
  </div>
</template>

<style scoped>
.number-stepper {
  display: grid;
  gap: var(--space-1);
  justify-items: start;
}

.number-stepper__label {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
}

.number-stepper__control {
  display: flex;
  align-items: center;
  gap: var(--space-1);
}

.number-stepper__input {
  width: var(--size-control);
  min-height: var(--size-control);
  padding: 0;
  border: var(--border-width) solid var(--color-border-strong);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text);
  font: inherit;
  font-weight: var(--font-weight-semibold);
  text-align: center;
}

.number-stepper__input:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.number-stepper__hint {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
