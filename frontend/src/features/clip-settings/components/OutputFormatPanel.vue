<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import OptionCard from '@/core/design-system/components/OptionCard.vue'
import PositionSlider from '@/core/design-system/components/PositionSlider.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import type { OutputMode } from '@/core/api/clipSettingsClient'

const props = defineProps<{
  /** Chosen output format. */
  mode: OutputMode
  /** Left-to-right crop position, 0 to 100. */
  cropPosition: number
  /** True when the video is already vertical: only "Original" makes sense then. */
  verticalSource: boolean
}>()

const emit = defineEmits<{
  /** A format card was chosen. */
  (e: 'mode', mode: OutputMode): void
  /** The crop position moved. */
  (e: 'position', position: number): void
}>()

const { t } = useI18n()

/** The cards in display order; the vertical ones are hidden for a vertical video. */
const MODES: { mode: OutputMode; vertical: boolean }[] = [
  { mode: 'original', vertical: false },
  { mode: 'fit_blur', vertical: true },
  { mode: 'follow_person', vertical: true },
  { mode: 'center_crop', vertical: true },
]

const visibleModes = computed(() =>
  MODES.filter((item) => !(props.verticalSource && item.vertical)).map((item) => item.mode),
)
</script>

<template>
  <section class="output-format">
    <SectionHeader
      :title="t('clipSettings.output.title')"
      :description="t('clipSettings.output.description')"
    />
    <InfoHint v-if="verticalSource">{{ t('clipSettings.output.verticalSource') }}</InfoHint>
    <div class="output-format__cards" role="group" :aria-label="t('clipSettings.output.label')">
      <OptionCard
        v-for="option in visibleModes"
        :key="option"
        :title="t(`clipSettings.output.${option}.title`)"
        :description="t(`clipSettings.output.${option}.hint`)"
        :selected="option === mode"
        @select="emit('mode', option)"
      >
        <svg
          class="output-format__icon"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.75"
          aria-hidden="true"
        >
          <template v-if="option === 'original'">
            <rect x="2.5" y="6" width="19" height="12" rx="2" />
          </template>
          <template v-else-if="option === 'fit_blur'">
            <rect x="7" y="2.5" width="10" height="19" rx="2" stroke-dasharray="2 2" />
            <rect x="4" y="9" width="16" height="6" rx="1" />
          </template>
          <template v-else-if="option === 'follow_person'">
            <circle cx="12" cy="8" r="3.5" />
            <path d="M5 21c0-4 3-6.5 7-6.5s7 2.5 7 6.5" />
          </template>
          <template v-else>
            <path d="M7 2.5v14.5h14.5M2.5 7H17v14.5" />
          </template>
        </svg>
      </OptionCard>
    </div>
    <template v-if="mode === 'center_crop' || mode === 'follow_person'">
      <PositionSlider
        :label="t('clipSettings.output.position.label')"
        :model-value="cropPosition"
        :start-label="t('clipSettings.output.position.left')"
        :end-label="t('clipSettings.output.position.right')"
        :value-text="t('clipSettings.output.position.valueText', { percent: cropPosition })"
        :hint="t('clipSettings.output.position.hint')"
        @update:model-value="emit('position', $event)"
      />
    </template>
    <InfoHint v-if="mode === 'follow_person'">{{ t('clipSettings.output.followNote') }}</InfoHint>
  </section>
</template>

<style scoped>
.output-format {
  display: grid;
  gap: var(--space-4);
}

.output-format__cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(var(--size-option-card-min), 1fr));
  gap: var(--space-3);
}

.output-format__icon {
  width: var(--size-icon);
  height: var(--size-icon);
  color: var(--color-primary);
}
</style>
