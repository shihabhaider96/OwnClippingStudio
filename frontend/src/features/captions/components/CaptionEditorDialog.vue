<script setup lang="ts">
import { nextTick, onMounted, ref, useId, watch } from 'vue'
import type { ClipCaptions } from '@/core/api/captionClient'
import type { CaptionErrorCode } from '../captionStore'
import CaptionEditorPanel from './CaptionEditorPanel.vue'

const props = defineProps<{
  /** Whether the editor is shown. The parent owns this state. */
  open: boolean
  /** The current clips with their lines. */
  clips: ClipCaptions[]
  /** Why the last change failed. */
  error?: CaptionErrorCode | null
  /** Stores one change; resolves to true when it was stored. */
  save: (
    clipNumber: number,
    index: number | null,
    text: string,
    startMs: number,
  ) => Promise<boolean>
  /** "Hide bad words in captions" is on. */
  hideBadWords?: boolean
  /** Shows (`true`) or masks again one offensive word; resolves to true when it was stored. */
  uncensor?: (clipNumber: number, word: string, show: boolean) => Promise<boolean>
}>()

const emit = defineEmits<{
  /** Fired on "Done", Escape or a click outside the editor. */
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
    class="caption-editor-dialog"
    :aria-labelledby="titleId"
    @cancel.prevent="emit('close')"
    @click.self="emit('close')"
  >
    <!-- Created anew on every opening, so a half-typed line is not left over. -->
    <CaptionEditorPanel
      v-if="open"
      :title-id="titleId"
      :clips="clips"
      :error="error"
      :save="save"
      :hide-bad-words="hideBadWords"
      :uncensor="uncensor"
      @close="emit('close')"
    />
  </dialog>
</template>

<style scoped>
/* The visible box is CaptionEditorPanel; the native dialog only provides the modal behaviour. */
.caption-editor-dialog {
  inline-size: min(100%, var(--size-player-max));
  max-inline-size: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  overflow: visible;
}

.caption-editor-dialog::backdrop {
  background: var(--color-overlay);
}
</style>
