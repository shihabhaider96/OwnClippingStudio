<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { thumbnailFrameUrl, thumbnailUrl } from '@/core/api/thumbnailClient'
import ModalDialog from '@/core/design-system/components/ModalDialog.vue'
import { useThumbnailStore } from '../thumbnailStore'
import ThumbnailEditor from './ThumbnailEditor.vue'

const props = defineProps<{
  jobId: string | null
  /** Clip being edited, or `null` while closed. */
  position: number | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'download', position: number): void
  (e: 'openFolder', position: number): void
}>()

const { t } = useI18n()
const store = useThumbnailStore()

const item = computed(() => (props.position === null ? undefined : store.itemOf(props.position)))
const design = computed(() => (props.position === null ? null : store.designFor(props.position)))

const previewSrc = computed(() =>
  props.jobId && item.value && item.value.version > 0
    ? thumbnailUrl(props.jobId, item.value.position, item.value.version)
    : null,
)
const frameSrcs = computed(() => {
  const current = item.value
  const id = props.jobId
  if (!id || !current) return []
  return Array.from({ length: current.frameCount }, (_, index) =>
    thumbnailFrameUrl(id, current.position, index, current.version),
  )
})
/** The failure of the last change, else why the clip has no thumbnail. */
const errorText = computed(() => {
  if (store.error) return t(`thumbnails.errors.${store.error}`)
  const code = item.value?.error
  return code ? t(`thumbnails.errors.${code}`) : ''
})

/** Draws what was typed last before the dialog goes away. */
function close(): void {
  if (props.position !== null) void store.flush(props.position)
  emit('close')
}
</script>

<template>
  <ModalDialog
    :open="position !== null && item !== undefined"
    :title="t('thumbnails.title', { number: position ?? 0 })"
    :close-label="t('thumbnails.close')"
    @close="close"
  >
    <ThumbnailEditor
      v-if="item && design"
      :item="item"
      :design="design"
      :preview-src="previewSrc"
      :frame-srcs="frameSrcs"
      :saving="store.saving"
      :error-text="errorText"
      @edit="store.edit(item.position, $event)"
      @commit="store.flush(item.position)"
      @make="store.make(item.position)"
      @download="emit('download', item.position)"
      @open-folder="emit('openFolder', item.position)"
    />
  </ModalDialog>
</template>
