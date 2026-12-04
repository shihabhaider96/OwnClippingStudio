<script setup lang="ts">
import IconButton from './IconButton.vue'

defineProps<{
  /** Id of the title element, for the surrounding dialog's aria-labelledby. */
  titleId: string
  /** Heading of the box. */
  title: string
  /** Accessible name of the close button. */
  closeLabel: string
}>()

defineEmits<{
  /** The close button was pressed. */
  (e: 'close'): void
}>()
</script>

<template>
  <div class="modal-panel">
    <div class="modal-panel__bar">
      <h2 :id="titleId" class="modal-panel__title">{{ title }}</h2>
      <IconButton :label="closeLabel" @click="$emit('close')">
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          aria-hidden="true"
        >
          <path d="m6 6 12 12M18 6 6 18" />
        </svg>
      </IconButton>
    </div>
    <slot />
  </div>
</template>

<style scoped>
.modal-panel {
  display: grid;
  gap: var(--space-4);
  max-block-size: var(--size-dialog-block-max);
  overflow: auto;
  padding: var(--space-5);
  border: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  color: var(--color-text);
  box-shadow: var(--shadow-lg);
}

.modal-panel__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.modal-panel__title {
  font-size: var(--font-size-lg);
  line-height: var(--line-height-tight);
}
</style>
