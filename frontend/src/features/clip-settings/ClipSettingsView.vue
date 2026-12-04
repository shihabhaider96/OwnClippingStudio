<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { previewFrameUrl, type SplitMode } from '@/core/api/clipSettingsClient'
import AppCard from '@/core/design-system/components/AppCard.vue'
import EmptyState from '@/core/design-system/components/EmptyState.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import SummaryNote from '@/core/design-system/components/SummaryNote.vue'
import SegmentedSelector from '@/core/design-system/components/SegmentedSelector.vue'
import SwitchField from '@/core/design-system/components/SwitchField.vue'
import { formatTime } from '@/core/utils/time'
import StepScreen from '@/features/shell/StepScreen.vue'
import MomentsSetup from '@/features/moments/MomentsSetup.vue'
import { useMomentsStore } from '@/features/moments/momentsStore'
import SourcePreview from '@/features/source/components/SourcePreview.vue'
import { useSourceStore } from '@/features/source/sourceStore'
import AutoSplitPanel from './components/AutoSplitPanel.vue'
import ClipRangeList from './components/ClipRangeList.vue'
import ManualClipsPanel from './components/ManualClipsPanel.vue'
import OutputFormatPanel from './components/OutputFormatPanel.vue'
import OutputFramePreview from './components/OutputFramePreview.vue'
import { useAppSettingsStore } from '@/features/app-settings/appSettingsStore'
import { useClipSettingsStore } from './clipSettingsStore'
import { useDebouncedValue } from './useDebouncedValue'

/** The picture is requested this long after the last change, so a slider drag asks only once. */
const PREVIEW_DELAY_MS = 300

const { t } = useI18n()
const sourceStore = useSourceStore()
const store = useClipSettingsStore()
const appSettings = useAppSettingsStore()
const moments = useMomentsStore()

onMounted(() => void appSettings.load())

/** Saves before leaving; the step is left only when the backend accepted the settings. */
async function saveAndContinue(): Promise<boolean> {
  await store.saveNow()
  return store.saveError === null
}

const modeOptions = computed(() => [
  { value: 'auto' as SplitMode, label: t('clipSettings.mode.auto') },
  { value: 'manual' as SplitMode, label: t('clipSettings.mode.manual') },
  { value: 'moments' as SplitMode, label: t('clipSettings.mode.moments') },
])
const modeHint = computed(() => t(`clipSettings.mode.${store.splitMode}Hint`))
/** The player jumps for the mode in use: manual clips seek, moments are also played. */
const seek = computed(() => (store.splitMode === 'moments' ? moments.playing : store.seek))

/** Address of the preview picture, or `null` when there is nothing valid to show. */
const frameAddress = computed(() =>
  store.isValid && store.loaded
    ? previewFrameUrl(Math.floor(store.firstClipStart), store.outputMode, store.cropPosition)
    : null,
)
const settledFrameAddress = useDebouncedValue(() => frameAddress.value, PREVIEW_DELAY_MS)
const formatTitle = computed(() => t(`clipSettings.output.${store.outputMode}.title`))

/** One line that says what the next step will do. */
const summary = computed(() => {
  const count = store.clips.length
  if (!store.isValid) {
    return store.splitMode === 'moments'
      ? t('clipSettings.summary.noMoments')
      : t('clipSettings.summary.none')
  }
  if (store.splitMode === 'auto') {
    return t(
      'clipSettings.summary.auto',
      { count, length: formatTime(store.lengthSeconds), format: formatTitle.value },
      count,
    )
  }
  const seconds = store.clips.reduce((sum, clip) => sum + (clip.end - clip.start), 0)
  const kind = store.splitMode === 'moments' ? 'moments' : 'manual'
  return t(
    `clipSettings.summary.${kind}`,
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
    :primary-label="t('clipSettings.next')"
    :primary-disabled="!store.isValid"
    next-step="style"
    :before-next="saveAndContinue"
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
            v-else-if="store.splitMode === 'manual'"
            :clips="store.manualClips"
            :total-seconds="store.total"
            :selected-index="store.selectedIndex"
            :errors="store.manualErrors"
            @select="store.selectClip($event)"
            @add="store.addManualClip()"
            @update="(index, change) => store.updateManualClip(index, change)"
            @remove="store.removeManualClip($event)"
          />
          <MomentsSetup v-else :video-seconds="store.total" />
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
        <InfoHint v-if="store.saveError" tone="error">
          {{ t('clipSettings.errors.saveTitle') }} {{ t(`clipSettings.errors.${store.saveError}`) }}
        </InfoHint>
        <SummaryNote>{{ summary }}</SummaryNote>
      </template>
    </template>
    <template #preview>
      <div class="clip-settings__preview">
        <SourcePreview :source="sourceStore.source" :seek="seek" />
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

.clip-settings__preview {
  display: grid;
  gap: var(--space-4);
}
</style>
