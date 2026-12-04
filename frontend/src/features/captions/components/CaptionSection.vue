<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { isWriting, type CaptionSettingsData, type CaptionsData } from '@/core/api/captionClient'
import ChipSelector from '@/core/design-system/components/ChipSelector.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import SegmentedSelector from '@/core/design-system/components/SegmentedSelector.vue'
import SwitchField from '@/core/design-system/components/SwitchField.vue'
import TemplateSection from '@/features/style/components/TemplateSection.vue'
import {
  CAPTION_HIGHLIGHTS,
  CAPTION_LANGUAGES,
  CAPTION_POSITIONS,
  CAPTION_QUALITIES,
  CAPTION_SIZES,
  CAPTION_SOURCES,
  CAPTION_TEMPLATES,
} from '../captionChoices'
import type { CaptionErrorCode } from '../captionStore'
import CaptionStatusPanel from './CaptionStatusPanel.vue'

const props = defineProps<{
  /** The chosen caption options. */
  settings: CaptionSettingsData
  /** The captions of the current video, or `null` while they are loading. */
  captions: CaptionsData | null
  /** Why the last caption request failed. */
  error?: CaptionErrorCode | null
  /** Disables every control. */
  disabled?: boolean
}>()

const emit = defineEmits<{
  /** One or more choices changed. */
  (e: 'change', value: Partial<CaptionSettingsData>): void
  /** "Write captions". */
  (e: 'generate'): void
  /** Stop writing. */
  (e: 'cancel'): void
  /** "Edit captions". */
  (e: 'edit'): void
}>()

const { t } = useI18n()

/** The template cards with their texts. */
const templates = computed(() =>
  CAPTION_TEMPLATES.map((value) => ({
    value,
    title: t(`captions.templates.${value}.title`),
    description: t(`captions.templates.${value}.description`),
  })),
)

/** Choices with their visible names, taken from the texts under `captions.<group>`. */
function named<T extends string>(group: string, values: readonly T[]) {
  return values.map((value) => ({ value, label: t(`captions.${group}.${value}`) }))
}

const on = computed(() => props.settings.template !== 'none')
/** The source of the words cannot change under a job that is writing them. */
const writing = computed(() => props.captions !== null && isWriting(props.captions.status))
</script>

<template>
  <div class="caption-section">
    <TemplateSection
      :title="t('captions.title')"
      :description="t('captions.description')"
      :options="templates"
      :selected="settings.template"
      :disabled="disabled"
      @select="emit('change', { template: $event })"
    />
    <template v-if="on">
      <div class="caption-section__group">
        <SectionHeader
          :level="3"
          :title="t('captions.positionTitle')"
          :description="t(`captions.positionHints.${settings.position}`)"
        />
        <SegmentedSelector
          :label="t('captions.positionTitle')"
          :options="named('positions', CAPTION_POSITIONS)"
          :model-value="settings.position"
          :disabled="disabled"
          @update:model-value="emit('change', { position: $event })"
        />
      </div>
      <div class="caption-section__group">
        <SectionHeader
          :level="3"
          :title="t('captions.sizeTitle')"
          :description="t('captions.sizeHint')"
        />
        <SegmentedSelector
          :label="t('captions.sizeTitle')"
          :options="named('sizes', CAPTION_SIZES)"
          :model-value="settings.size"
          :disabled="disabled"
          @update:model-value="emit('change', { size: $event })"
        />
      </div>
      <div v-if="settings.template === 'word_highlight'" class="caption-section__group">
        <SectionHeader
          :level="3"
          :title="t('captions.highlightTitle')"
          :description="t('captions.highlightHint')"
        />
        <ChipSelector
          :label="t('captions.highlightTitle')"
          :options="named('highlights', CAPTION_HIGHLIGHTS)"
          :model-value="settings.highlight"
          :disabled="disabled"
          @update:model-value="emit('change', { highlight: $event })"
        />
      </div>
      <div class="caption-section__group">
        <SectionHeader
          :level="3"
          :title="t('captions.sourceTitle')"
          :description="t(`captions.sourceHints.${settings.source}`)"
        />
        <SegmentedSelector
          :label="t('captions.sourceTitle')"
          :options="named('sources', CAPTION_SOURCES)"
          :model-value="settings.source"
          :disabled="disabled || writing"
          @update:model-value="emit('change', { source: $event })"
        />
      </div>
      <div v-if="settings.source === 'auto'" class="caption-section__group">
        <SectionHeader
          :level="3"
          :title="t('captions.languageTitle')"
          :description="t('captions.languageHint')"
        />
        <ChipSelector
          :label="t('captions.languageTitle')"
          :options="named('languages', CAPTION_LANGUAGES)"
          :model-value="settings.language"
          :disabled="disabled"
          @update:model-value="emit('change', { language: $event })"
        />
      </div>
      <div v-if="settings.source === 'auto'" class="caption-section__group">
        <SectionHeader
          :level="3"
          :title="t('captions.qualityTitle')"
          :description="t(`captions.qualityHints.${settings.quality}`)"
        />
        <SegmentedSelector
          :label="t('captions.qualityTitle')"
          :options="named('qualities', CAPTION_QUALITIES)"
          :model-value="settings.quality"
          :disabled="disabled || writing"
          @update:model-value="emit('change', { quality: $event })"
        />
      </div>
      <CaptionStatusPanel
        :quality="settings.quality"
        :captions="captions"
        :source="settings.source"
        :error="error"
        :disabled="disabled"
        @generate="emit('generate')"
        @cancel="emit('cancel')"
        @edit="emit('edit')"
      />
      <SwitchField
        :model-value="settings.saveSubtitleFile"
        :label="t('captions.saveFile')"
        :hint="t('captions.saveFileHint')"
        :disabled="disabled"
        @update:model-value="emit('change', { saveSubtitleFile: $event })"
      />
    </template>
  </div>
</template>

<style scoped>
.caption-section {
  display: grid;
  gap: var(--space-5);
}

.caption-section__group {
  display: grid;
  justify-items: start;
  gap: var(--space-2);
}
</style>
