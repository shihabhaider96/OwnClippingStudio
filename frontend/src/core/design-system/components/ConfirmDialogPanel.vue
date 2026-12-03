<script setup lang="ts">
import PrimaryButton from './PrimaryButton.vue'
import SecondaryButton from './SecondaryButton.vue'
import TextButton from './TextButton.vue'

defineProps<{
  /** Id of the title element, so the surrounding dialog can reference it with aria-labelledby. */
  titleId: string
  /** Id of the message element, for aria-describedby. */
  messageId: string
  /** Question, e.g. "Delete this clip?". */
  title: string
  /** What will happen and whether it can be undone. */
  message: string
  /** Text of the confirm button; name the action ("Delete clip"), not "OK". */
  confirmLabel: string
  /** Text of the cancel button. */
  cancelLabel: string
  /** Marks a destructive action: the confirm button gets the error color. */
  danger?: boolean
}>()

defineEmits<{
  /** Fired when the person confirms. */
  (e: 'confirm'): void
  /** Fired when the person cancels. */
  (e: 'cancel'): void
}>()
</script>

<template>
  <div class="confirm-panel">
    <h2 :id="titleId" class="confirm-panel__title">{{ title }}</h2>
    <p :id="messageId" class="confirm-panel__message">{{ message }}</p>
    <div class="confirm-panel__actions">
      <SecondaryButton @click="$emit('cancel')">{{ cancelLabel }}</SecondaryButton>
      <TextButton v-if="danger" danger @click="$emit('confirm')">{{ confirmLabel }}</TextButton>
      <PrimaryButton v-else @click="$emit('confirm')">{{ confirmLabel }}</PrimaryButton>
    </div>
  </div>
</template>

<style scoped>
.confirm-panel {
  display: grid;
  gap: var(--space-3);
  width: 100%;
  max-width: var(--size-dialog-max);
  padding: var(--space-5);
  border: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  color: var(--color-text);
  box-shadow: var(--shadow-lg);
}

.confirm-panel__title {
  font-size: var(--font-size-lg);
  line-height: var(--line-height-tight);
}

.confirm-panel__message {
  color: var(--color-text-muted);
}

.confirm-panel__actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
  margin-top: var(--space-3);
}
</style>
