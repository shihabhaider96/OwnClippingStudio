<script setup lang="ts">
import { nextTick, onMounted, ref, useId, watch } from 'vue'
import ConfirmDialogPanel from './ConfirmDialogPanel.vue'

const props = defineProps<{
  /** Whether the dialog is shown. The parent owns this state. */
  open: boolean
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

const emit = defineEmits<{
  /** Fired when the person confirms. */
  (e: 'confirm'): void
  /** Fired on Cancel, Escape or a click outside the dialog. */
  (e: 'cancel'): void
}>()

const dialog = ref<HTMLDialogElement | null>(null)
const titleId = useId()
const messageId = useId()

/** Opens or closes the native modal dialog so the browser handles focus trapping and Escape. */
function syncOpenState(): void {
  const element = dialog.value
  if (!element) return
  if (props.open && !element.open) element.showModal()
  if (!props.open && element.open) element.close()
}

onMounted(syncOpenState)
watch(
  () => props.open,
  () => nextTick(syncOpenState),
)
</script>

<template>
  <dialog
    ref="dialog"
    class="confirm-dialog"
    :aria-labelledby="titleId"
    :aria-describedby="messageId"
    @cancel.prevent="emit('cancel')"
    @click.self="emit('cancel')"
  >
    <ConfirmDialogPanel
      :title-id="titleId"
      :message-id="messageId"
      :title="title"
      :message="message"
      :confirm-label="confirmLabel"
      :cancel-label="cancelLabel"
      :danger="danger"
      @confirm="emit('confirm')"
      @cancel="emit('cancel')"
    />
  </dialog>
</template>

<style scoped>
/* The visible box is ConfirmDialogPanel; the native dialog only provides the modal behaviour. */
.confirm-dialog {
  width: 100%;
  max-width: var(--size-dialog-max);
  padding: 0;
  border: 0;
  background: transparent;
  overflow: visible;
}

.confirm-dialog::backdrop {
  background: var(--color-overlay);
}
</style>
