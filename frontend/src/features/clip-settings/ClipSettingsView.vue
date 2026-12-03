<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { previewFrameUrl, type SplitMode } from '@/core/api/clipSettingsClient'
import AppCard from '@/core/design-system/components/AppCard.vue'
import EmptyState from '@/core/design-system/components/EmptyState.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import SegmentedSelector from '@/core/design-system/components/SegmentedSelector.vue'
import SwitchField from '@/core/design-system/components/SwitchField.vue'
import { formatBytes } from '@/core/utils/bytes'
import { formatTime } from '@/core/utils/time'
import StepScreen from '@/features/shell/StepScreen.vue'
import SourcePreview from '@/features/source/components/SourcePreview.vue'
import { useSourceStore } from '@/features/source/sourceStore'
import AutoSplitPanel from './components/AutoSplitPanel.vue'
import ClipRangeList from './components/ClipRangeList.vue'
import ManualClipsPanel from './components/ManualClipsPanel.vue'
import OutputFormatPanel from './components/OutputFormatPanel.vue'
import OutputFramePreview from './components/OutputFramePreview.vue'
import { useAppSettingsStore } from '@/features/app-settings/appSettingsStore'
import { useJobStore } from '@/features/results/jobStore'
import { useClipSettingsStore } from './clipSettingsStore'
import { useDebouncedValue } from './useDebouncedValue'

/** The picture is requested this long after the last change, so a slider drag asks only once. */
const PREVIEW_DELAY_MS = 300

const { t } = useI18n()
const sourceStore = useSourceStore()
const store = useClipSettingsStore()
const jobStore = useJobStore()
const appSettings = useAppSettingsStore()

onMounted(() => void appSettings.load())

/** Why the job could not start, in words (with the disk numbers when the disk is too small). */
const startErrorText = computed(() => {
  const code = jobStore.startError
  if (!code) return null
  if (code === 'not_enough_space') {
    const shortage = jobStore.shortage
    return shortage
      ? t('clipSettings.startErrors.not_enough_space', {
          needed: formatBytes(shortage.needed),
          free: formatBytes(shortage.free),
        })
      : t('clipSettings.startErrors.not_enough_space_unknown')
  }
  return t(`clipSettings.startErrors.${code}`)
})

const modeOptions = computed(() => [
  { value: 'auto' as SplitMode, label: t('clipSettings.mode.auto') },
  { value: 'manual' as SplitMode, label: t('clipSettings.mode.manual') },
])
const modeHint = computed(() =>
  store.splitMode === 'auto' ? t('clipSettings.mode.autoHint') : t('clipSettings.mode.manualHint'),
)

/** Address of the preview picture, or `null` when there is nothing valid to show. */
const frameAddress = computed(() =>
  store.isValid && store.loaded
    ? previewFrameUrl(store.firstClipStart, store.outputMode, store.cropPosition)
    : null,
)
const settledFrameAddress = useDebouncedValue(() => frameAddress.value, PREVIEW_DELAY_MS)
const formatTitle = computed(() => t(`clipSettings.output.${store.outputMode}.title`))

/** One line that says what the next step will do. */
const summary = computed(() => {
  const count = store.clips.length
  if (!store.isValid) return t('clipSettings.summary.none')
  if (store.splitMode === 'auto') {
    return t(
      'clipSettings.summary.auto',
      { count, length: formatTime(store.lengthSeconds), format: formatTitle.value },
      count,
    )
  }
  const seconds = store.clips.reduce((sum, clip) => sum + (clip.end - clip.start), 0)
  return t(
    'clipSettings.summary.manual',
    { count, total: formatTime(seconds), format: formatTitle.value },
    count,
  )
})

/** Length in seconds of a short last clip, or `null` when there is nothing to warn about. */
const shortLastSeconds = computed(() => {
  const last = store.clips[store.clips.length - 1]
  return store.lastShort && last ? last.end - last.start : null
})
</script>

<template>
  <StepScreen
    :primary-label="t('clipSettings.create', { count: store.clips.length }, store.clips.length)"
    :primary-disabled="!store.isValid"
    next-step="results"
    :before-next="() => jobStore.start()"
  >
    <template #settings>
      <EmptyState
        v-if="!sourceStore.source || !sourceStore.source.isClippable"
        :title="t('clipSettings.empty.title')"
        :description="t('clipSettings.empty.description')"
      />
      <template v-else>
        <AppCard>
          <SectionHeader
            :title="t('clipSettings.title')"
            :description="t('clipSettings.description')"
          />
          <SegmentedSelector
            :label="t('clipSettings.mode.label')"
            :options="modeOptions"
            :model-value="store.splitMode"
            @update:model-value="store.setSplitMode($event)"
          />
          <p class="clip-settings__mode-hint">{{ modeHint }}</p>
          <AutoSplitPanel
            v-if="store.splitMode === 'auto'"
            :total-seconds="store.total"
            :length-seconds="store.lengthSeconds"
            :custom-length="store.customLength"
            :length-chips="store.lengthChips"
            :clip-count="store.clipCount"
            :count-chips="store.countChips"
            :max-clips="store.maxClips"
            :start-from="store.startFrom"
            @choose-length="store.chooseLength($event)"
            @custom-length="store.setCustomLength($event)"
            @count="store.setClipCount($event)"
            @use-all="store.useAll()"
            @start-from="store.setStartFrom($event)"
          />
          <ManualClipsPanel
            v-else
            :clips="store.manualClips"
            :total-seconds="store.total"
            :selected-index="store.selectedIndex"
            :errors="store.manualErrors"
            @select="store.selectClip($event)"
            @add="store.addManualClip()"
            @update="(index, change) => store.updateManualClip(index, change)"
            @remove="store.removeManualClip($event)"
          />
          <ClipRangeList
            v-if="store.splitMode === 'auto'"
            :clips="store.clips"
            :video-seconds="store.total"
            :short-last-seconds="shortLastSeconds"
          />
        </AppCard>
        <AppCard>
          <OutputFormatPanel
            :mode="store.outputMode"
            :crop-position="store.cropPosition"
            :vertical-source="store.sourceVertical"
            @mode="store.setOutputMode($event)"
            @position="store.setCropPosition($event)"
          />
        </AppCard>
        <AppCard>
          <SwitchField
            :model-value="appSettings.keepDownloads"
            :label="t('clipSettings.keepDownloads.label')"
            :hint="t('clipSettings.keepDownloads.hint')"
            :disabled="appSettings.saving"
            @update:model-value="appSettings.setKeepDownloads($event)"
          />
          <InfoHint v-if="appSettings.failed" tone="error">
            {{ t('clipSettings.keepDownloads.failed') }}
          </InfoHint>
        </AppCard>
        <InfoHint v-if="startErrorText" tone="error">
          {{ t('clipSettings.startErrors.title') }} {{ startErrorText }}
        </InfoHint>
        <InfoHint v-if="store.saveError" tone="error">
          {{ t('clipSettings.errors.saveTitle') }} {{ t(`clipSettings.errors.${store.saveError}`) }}
        </InfoHint>
        <p class="clip-settings__summary" role="status">{{ summary }}</p>
      </template>
    </template>
    <template #preview>
      <div class="clip-settings__preview">
        <SourcePreview :source="sourceStore.source" :seek="store.seek" />
        <OutputFramePreview
          v-if="settledFrameAddress && sourceStore.source?.isClippable"
          :src="settledFrameAddress"
          :alt="t('clipSettings.frame.alt', { mode: formatTitle })"
          :time-label="formatTime(store.firstClipStart)"
          :vertical="store.outputMode !== 'original'"
        />
      </div>
    </template>
  </StepScreen>
</template>

<style scoped>
.clip-settings__mode-hint {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.clip-settings__summary {
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  background: var(--color-primary-soft);
  font-weight: var(--font-weight-semibold);
}

.clip-settings__preview {
  display: grid;
  gap: var(--space-4);
}
</style>
