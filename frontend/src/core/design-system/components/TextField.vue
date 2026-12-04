<script setup lang="ts">
import { computed, useId } from 'vue'

const props = withDefaults(
  defineProps<{
    /** Visible label; every field has one (placeholders are not labels). */
    label: string
    /** One helper line under the field. Replaced by `error` while there is an error. */
    hint?: string
    /** Error message saying what is wrong and how to fix it. Marks the field invalid. */
    error?: string
    /** Native input type. */
    type?: 'text' | 'url' | 'search'
    /** Example value shown while empty. */
    placeholder?: string
    /** The most characters that can be typed. */
    maxlength?: number
    /** Virtual keyboard / autofill hint, e.g. `numeric`. */
    inputmode?: 'text' | 'numeric' | 'url'
    /** Disables the field. */
    disabled?: boolean
    /** Bigger text and height for the one main field of a screen. */
    large?: boolean
  }>(),
  {
    hint: undefined,
    error: undefined,
    type: 'text',
    placeholder: undefined,
    maxlength: undefined,
    inputmode: undefined,
    disabled: false,
    large: false,
  },
)

const emit = defineEmits<{
  /** Fired when the field loses focus; use it to validate or commit the value. */
  (e: 'blur'): void
  /** Fired when Enter is pressed inside the field. */
  (e: 'enter'): void
}>()

/** The text of the field (v-model). */
const model = defineModel<string>({ required: true })

const id = useId()
const messageId = `${id}-message`
const message = computed(() => props.error ?? props.hint)
</script>

<template>
  <div class="text-field">
    <label class="text-field__label" :for="id">{{ label }}</label>
    <input
      :id="id"
      v-model="model"
      class="text-field__input"
      :class="{ 'text-field__input--error': error, 'text-field__input--large': large }"
      :type="type"
      dir="auto"
      :placeholder="placeholder"
      :maxlength="maxlength"
      :inputmode="inputmode"
      :disabled="disabled"
      :aria-invalid="error ? 'true' : undefined"
      :aria-describedby="message ? messageId : undefined"
      @blur="emit('blur')"
      @keydown.enter="emit('enter')"
    />
    <p
      v-if="message"
      :id="messageId"
      class="text-field__message"
      :class="{ 'text-field__message--error': error }"
    >
      {{ message }}
    </p>
  </div>
</template>

<style scoped>
.text-field {
  display: grid;
  /* Side by side with a taller field, the label and input must not drift apart. */
  align-content: start;
  gap: var(--space-1);
}

.text-field__label {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
}

.text-field__input {
  /* A browser gives inputs a width of their own, which would spill out of a narrow field. */
  inline-size: 100%;
  min-inline-size: 0;
  min-height: var(--size-control);
  padding: 0 var(--space-3);
  border: var(--border-width) solid var(--color-border-strong);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text);
  font: inherit;
}

.text-field__input--large {
  min-height: calc(var(--size-control) * 1.25);
  font-size: var(--font-size-lg);
}

.text-field__input::placeholder {
  color: var(--color-text-muted);
}

.text-field__input--error {
  border-color: var(--color-danger);
  border-width: var(--border-width-strong);
}

.text-field__input:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.text-field__message {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.text-field__message--error {
  color: var(--color-danger);
}
</style>
