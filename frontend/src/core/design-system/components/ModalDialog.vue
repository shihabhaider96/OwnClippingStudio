<script setup lang="ts">
import { ref, useId } from 'vue'
import { useModalDialog } from '../useModalDialog'
import ModalPanel from './ModalPanel.vue'

const props = defineProps<{
  /** Whether the dialog is shown. The parent owns this state. */
  open: boolean
  /** Heading of the dialog. */
  title: string
  /** Accessible name of the close button. */
  closeLabel: string
}>()

const emit = defineEmits<{
  /** Fired on the close button, Escape or a click outside the dialog. */
  (e: 'close'): void
}>()

const dialog = ref<HTMLDialogElement | null>(null)
useModalDialog(dialog, () => props.open)
const titleId = useId()
</script>

<template>
  <dialog
    ref="dialog"
    class="modal-dialog"
    :aria-labelledby="titleId"
    @cancel.prevent="emit('close')"
    @click.self="emit('close')"
  >
    <ModalPanel
      v-if="open"
      :title-id="titleId"
      :title="title"
      :close-label="closeLabel"
      @close="emit('close')"
    >
      <slot />
    </ModalPanel>
  </dialog>
</template>

<style scoped>
/* The visible box is ModalPanel; the native dialog only provides the modal behaviour. */
.modal-dialog {
  inline-size: min(100%, var(--size-player-max));
  max-inline-size: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  overflow: visible;
}

.modal-dialog::backdrop {
  background: var(--color-overlay);
}
</style>
