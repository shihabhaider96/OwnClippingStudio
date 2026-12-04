<script setup lang="ts">
defineProps<{
  /** Accessible name of the box; shown next to it unless `hideLabel` is set. */
  label: string
  /** Keeps the name for screen readers only (when the surrounding content says it already). */
  hideLabel?: boolean
  /** Disables the box. */
  disabled?: boolean
}>()

/** True when the box is ticked. */
const model = defineModel<boolean>({ required: true })
</script>

<template>
  <label class="check-field" :class="{ 'check-field--disabled': disabled }">
    <input v-model="model" class="check-field__box" type="checkbox" :disabled="disabled" />
    <span :class="hideLabel ? 'visually-hidden' : 'check-field__label'">{{ label }}</span>
  </label>
</template>

<style scoped>
.check-field {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-3);
  min-width: var(--size-control-sm);
  min-height: var(--size-control);
  cursor: pointer;
}

.check-field--disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.check-field__box {
  flex: none;
  inline-size: var(--size-icon);
  block-size: var(--size-icon);
  margin: 0;
  accent-color: var(--color-primary);
  cursor: inherit;
}
</style>
