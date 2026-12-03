<script setup lang="ts">
import { nextTick, onMounted, ref, useId, watch } from 'vue'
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
const titleId = useId()

/** Opens or closes the native modal so the browser handles focus trapping and Escape. */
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
