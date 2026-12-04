<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  isWriting,
  type CaptionQuality,
  type CaptionSource,
  type CaptionsData,
} from '@/core/api/captionClient'
import ConfirmDialog from '@/core/design-system/components/ConfirmDialog.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import ProgressCard from '@/core/design-system/components/ProgressCard.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import TextButton from '@/core/design-system/components/TextButton.vue'
import { toJobErrorCode } from '../captionChoices'
import type { CaptionErrorCode } from '../captionStore'

const props = defineProps<{
  /** The captions of the current video, or `null` while they are loading. */
  captions: CaptionsData | null
  /** Whether the words are written by the app or typed. */
  source: CaptionSource
  /** The model chosen for writing. */
  quality: CaptionQuality
  /** Why the last request failed. */
  error?: CaptionErrorCode | null
  /** Disables the buttons. */
  disabled?: boolean
}>()

const emit = defineEmits<{
  /** "Write captions". */
  (e: 'generate'): void
  /** Writing was stopped (after the person confirmed). */
  (e: 'cancel'): void
  /** "Edit captions". */
  (e: 'edit'): void
}>()

const { t } = useI18n()

/** True while the "Stop writing captions?" question is shown. */
const confirming = ref(false)

const writing = computed(() => props.captions !== null && isWriting(props.captions.status))
const usable = computed(() => props.captions?.exists === true && !props.captions.outdated)
const lineCount = computed(() =>
  (props.captions?.clips ?? []).reduce((total, clip) => total + clip.lines.length, 0),
)
/** Typed captions can always be edited; written ones once they fit the clips. */
const editable = computed(() => !writing.value && (props.source === 'own' || usable.value))

/** The line under "Write captions"; it announces a download that is still needed. */
const writeHint = computed(() => {
  if (props.captions?.readyModels.includes(props.quality) !== false) {
    return t('captions.writeHint')
  }
  return t('captions.writeFirstHint', { size: t(`captions.modelSizes.${props.quality}`) })
})

/** What the running job is doing, in words. */
const stageText = computed(() => {
  const progress = props.captions?.progress
  if (!progress) return t('captions.stages.waiting')
  return t(`captions.stages.${progress.stage}`, {
    clip: progress.clipNumber,
    count: progress.clipCount,
  })
})

/** The bar has no length while the job waits for its turn. */
const percent = computed(() => {
  const progress = props.captions?.progress
  return !progress || progress.stage === 'waiting' ? null : progress.percent
})

/** The one line that says where the captions stand. */
const note = computed<{ tone: 'info' | 'success' | 'warning' | 'error'; text: string } | null>(
  () => {
    const captions = props.captions
    if (!captions || writing.value) return null
    if (captions.outdated) return { tone: 'warning', text: t('captions.outdated') }
    // A failed attempt to write them does not matter once the person types the lines.
    if (captions.status === 'failed' && props.source === 'auto') {
      return { tone: 'error', text: t(`captions.jobErrors.${toJobErrorCode(captions.error)}`) }
    }
    if (lineCount.value > 0) {
      const key = captions.status === 'cancelled' ? 'captions.stopped' : 'captions.ready'
      return { tone: 'success', text: t(key, { count: lineCount.value }, lineCount.value) }
    }
    if (captions.status === 'done') return { tone: 'warning', text: t('captions.noneFound') }
    return null
  },
)

/** Stops writing once the person confirmed. */
function confirmCancel(): void {
  confirming.value = false
  emit('cancel')
}
</script>

<template>
  <div class="caption-status">
    <template v-if="writing">
      <ProgressCard :title="t('captions.writing')" :status-label="stageText" :percent="percent">
        <TextButton :disabled="disabled" @click="confirming = true">
          {{ t('captions.stop') }}
        </TextButton>
      </ProgressCard>
      <InfoHint v-if="captions?.progress?.stage === 'downloading_model'">
        {{ t('captions.modelDownload', { size: t(`captions.modelSizes.${captions.quality}`) }) }}
      </InfoHint>
    </template>
    <InfoHint v-if="note" :tone="note.tone">{{ note.text }}</InfoHint>
    <InfoHint v-if="error" tone="error">{{ t(`captions.errors.${error}`) }}</InfoHint>
    <template v-if="!writing">
      <div class="caption-status__actions">
        <SecondaryButton v-if="source === 'auto'" :disabled="disabled" @click="emit('generate')">
          {{ lineCount > 0 || captions?.outdated ? t('captions.writeAgain') : t('captions.write') }}
        </SecondaryButton>
        <SecondaryButton v-if="editable" :disabled="disabled" @click="emit('edit')">
          {{ t('captions.edit') }}
        </SecondaryButton>
      </div>
      <p v-if="source === 'auto'" class="caption-status__hint">{{ writeHint }}</p>
    </template>
    <ConfirmDialog
      :open="confirming && writing"
      :title="t('captions.stopDialog.title')"
      :message="t('captions.stopDialog.message')"
      :confirm-label="t('captions.stopDialog.confirm')"
      :cancel-label="t('captions.stopDialog.cancel')"
      danger
      @confirm="confirmCancel"
      @cancel="confirming = false"
    />
  </div>
</template>

<style scoped>
.caption-status {
  display: grid;
  gap: var(--space-3);
}

.caption-status__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.caption-status__hint {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
