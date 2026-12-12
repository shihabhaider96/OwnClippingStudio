<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { CaptionLanguage, CaptionQuality } from '@/core/api/captionClient'
import { isSearching, type MomentStage, type MomentsData } from '@/core/api/momentClient'
import ChipSelector from '@/core/design-system/components/ChipSelector.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import ProgressCard from '@/core/design-system/components/ProgressCard.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import SegmentedSelector from '@/core/design-system/components/SegmentedSelector.vue'
import { formatBytes } from '@/core/utils/bytes'
import { CAPTION_LANGUAGES, CAPTION_QUALITIES } from '@/features/captions/captionChoices'
import type { MomentErrorCode } from '../momentsStore'
import { estimateMinutes, recommendsBetter, searchFailure } from '../momentText'

const props = defineProps<{
  /** The moments of the video, or `null` while they are loading. */
  data: MomentsData | null
  /** The chosen language and speech model. */
  language: CaptionLanguage
  quality: CaptionQuality
  /** Why the last request failed. */
  error?: MomentErrorCode | null
  /** True while a search is being started. */
  starting?: boolean
}>()

const emit = defineEmits<{
  /** Another language or speech model was chosen. */
  (e: 'choose', value: { language?: CaptionLanguage; quality?: CaptionQuality }): void
  /** "Find moments". */
  (e: 'find'): void
  /** "Search again": other moments on purpose. */
  (e: 'again'): void
  /** "Stop". */
  (e: 'cancel'): void
}>()

const { t } = useI18n()

const languages = computed(() =>
  CAPTION_LANGUAGES.map((value) => ({ value, label: t(`captions.languages.${value}`) })),
)
const qualities = computed(() =>
  CAPTION_QUALITIES.map((value) => ({ value, label: t(`captions.qualities.${value}`) })),
)

const searching = computed(() => props.data !== null && isSearching(props.data.status))
/** "Listening to the video…", "Finding moments…" and the like. */
const stage = computed(() => {
  const current: MomentStage = props.data?.progress?.stage ?? 'waiting'
  return t(`moments.stages.${current}`)
})
const percent = computed(() => props.data?.progress?.percent ?? null)
const downloadSize = computed(() =>
  (props.data?.downloads ?? []).reduce((sum, item) => sum + item.sizeBytes, 0),
)
const minutes = computed(() => estimateMinutes(props.data?.estimateSeconds ?? 0))
const betterAdvised = computed(
  () => recommendsBetter(props.language) || recommendsBetter(props.data?.spoken ?? null),
)
/** Auto heard Hindi: Urdu and Hindi sound alike, and Urdu script needs Urdu chosen. */
const maybeUrdu = computed(() => props.language === 'auto' && props.data?.spoken === 'hi')
const foundNothing = computed(
  () => props.data?.status === 'done' && props.data.moments.length === 0,
)
</script>

<template>
  <div class="moment-search">
    <SectionHeader
      :level="3"
      :title="t('moments.search.title')"
      :description="t('moments.search.description')"
    />
    <template v-if="searching">
      <ProgressCard
        :title="stage"
        :status-label="
          percent === null
            ? t('moments.search.working')
            : t('moments.search.percent', { percent: Math.round(percent) })
        "
        :percent="data?.progress?.stage === 'waiting' ? null : percent"
      >
        <SecondaryButton @click="emit('cancel')">{{ t('moments.search.stop') }}</SecondaryButton>
      </ProgressCard>
      <p class="moment-search__note">{{ t('moments.search.keepWorking') }}</p>
    </template>
    <template v-else>
      <div class="moment-search__group">
        <SectionHeader
          :level="3"
          :title="t('moments.search.languageTitle')"
          :description="t('moments.search.languageHint')"
        />
        <ChipSelector
          :label="t('moments.search.languageTitle')"
          :options="languages"
          :model-value="language"
          @update:model-value="emit('choose', { language: $event })"
        />
      </div>
      <div class="moment-search__group">
        <SectionHeader
          :level="3"
          :title="t('captions.qualityTitle')"
          :description="t(`captions.qualityHints.${quality}`)"
        />
        <SegmentedSelector
          :label="t('captions.qualityTitle')"
          :options="qualities"
          :model-value="quality"
          @update:model-value="emit('choose', { quality: $event })"
        />
        <InfoHint v-if="maybeUrdu">{{ t('moments.search.maybeUrdu') }}</InfoHint>
        <InfoHint v-if="betterAdvised" :tone="quality === 'better' ? 'info' : 'warning'">
          {{ t('moments.search.betterAdvised') }}
        </InfoHint>
      </div>
      <InfoHint>{{ t('moments.search.closeOthers') }}</InfoHint>
      <InfoHint v-if="data?.status === 'failed'" tone="error">
        {{ t(`moments.failures.${searchFailure(data.error)}`) }}
      </InfoHint>
      <InfoHint v-else-if="data?.status === 'cancelled'" tone="warning">
        {{ t('moments.search.stopped') }}
      </InfoHint>
      <InfoHint v-else-if="foundNothing" tone="warning">
        {{ t('moments.search.nothing') }}
      </InfoHint>
      <div class="moment-search__start">
        <SecondaryButton
          :disabled="!data || starting"
          @click="data?.status === 'done' ? emit('again') : emit('find')"
        >
          {{ data?.status === 'done' ? t('moments.search.again') : t('moments.search.find') }}
        </SecondaryButton>
        <p v-if="data" class="moment-search__note">
          {{ t('moments.search.estimate', { count: minutes }, minutes) }}
          <template v-if="!data.onCard">{{ t('moments.search.onProcessor') }}</template>
          <template v-if="downloadSize > 0">
            {{ t('moments.search.download', { size: formatBytes(downloadSize) }) }}
          </template>
        </p>
      </div>
    </template>
    <InfoHint v-if="error" tone="error">{{ t(`moments.errors.${error}`) }}</InfoHint>
  </div>
</template>

<style scoped>
.moment-search,
.moment-search__group,
.moment-search__start {
  display: grid;
  gap: var(--space-3);
}

.moment-search__start {
  justify-items: start;
}

.moment-search__note {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
