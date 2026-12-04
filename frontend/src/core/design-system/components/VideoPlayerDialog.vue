<script setup lang="ts">
import { ref, useId } from 'vue'
import { useModalDialog } from '../useModalDialog'
import VideoPlayerPanel from './VideoPlayerPanel.vue'

const props = defineProps<{
  /** Whether the player is shown. The parent owns this state. */
  open: boolean
  /** What is playing, e.g. "Clip 2". */
  title: string
  /** Address of the video. */
  src: string | null
  /** Accessible name of the close button. */
  closeLabel: string
}>()

const emit = defineEmits<{
  /** Fired on the close button, Escape or a click outside the player. */
  (e: 'close'): void
}>()

const dialog = ref<HTMLDialogElement | null>(null)
useModalDialog(dialog, () => props.open)
const titleId = useId()
</script>

<template>
  <dialog
    ref="dialog"
    class="player-dialog"
    :aria-labelledby="titleId"
    @cancel.prevent="emit('close')"
    @click.self="emit('close')"
  >
    <VideoPlayerPanel
      :title-id="titleId"
      :title="title"
      :src="open ? src : null"
      :close-label="closeLabel"
      @close="emit('close')"
    />
  </dialog>
</template>

<style scoped>
/* The visible box is VideoPlayerPanel; the native dialog only provides the modal behaviour. */
.player-dialog {
  inline-size: min(100%, var(--size-player-max));
  max-inline-size: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  overflow: visible;
}

.player-dialog::backdrop {
  background: var(--color-overlay);
}
</style>
