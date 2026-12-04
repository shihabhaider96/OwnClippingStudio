<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { PreviewPart } from '@/core/api/styleClient'
import AppCard from '@/core/design-system/components/AppCard.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import LoadingState from '@/core/design-system/components/LoadingState.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import SegmentedSelector from '@/core/design-system/components/SegmentedSelector.vue'
import TextButton from '@/core/design-system/components/TextButton.vue'
import type { PreviewPhase } from '../styleStore'

const props = defineProps<{
  /** The end of the clip the preview shows. */
  part: PreviewPart
  /** Address of the last finished preview, or `null`. */
  src: string | null
  /** What the renderer is doing. */
  phase: PreviewPhase
  /** True when something is chosen for the shown part (otherwise there is nothing to preview). */
  hasTemplate: boolean
  /** True when captions are on, which adds their preview. */
  captions?: boolean
  /** False for the "Original" format, whose preview is not 9:16. */
  vertical: boolean
  /** True for "Follow the person", whose preview only shows the centre. */
  follows: boolean
}>()

defineEmits<{
  /** The other end of the clip was chosen. */
  (e: 'part', value: PreviewPart): void
  /** "Try again" after a failed preview. */
  (e: 'retry'): void
}>()

const { t } = useI18n()

/** The two ends of a clip and, with captions on, the captions, as segments. */
function partOptions(): { value: PreviewPart; label: string }[] {
  const parts: PreviewPart[] = props.captions ? ['intro', 'outro', 'captions'] : ['intro', 'outro']
  return parts.map((value) => ({ value, label: t(`style.preview.${value}`) }))
}

/** The line shown while a preview is being made. */
function busyText(): string {
  return props.phase === 'waiting' ? t('style.preview.waiting') : t('style.preview.preparing')
}
</script>

<template>
  <AppCard elevated>
    <SectionHeader
      :title="t('style.preview.title')"
      :description="t('style.preview.description')"
    />
    <SegmentedSelector
      :label="t('style.preview.partLabel')"
      :options="partOptions()"
      :model-value="part"
      @update:model-value="$emit('part', $event)"
    />
    <div class="style-preview__frame" :class="{ 'style-preview__frame--wide': !vertical }">
      <video
        v-if="src"
        :key="src"
        class="style-preview__video"
        :src="src"
        :aria-label="t('style.preview.videoLabel')"
        controls
        autoplay
        loop
        muted
        playsinline
      />
      <p v-else-if="phase === 'idle'" class="style-preview__empty">
        {{ hasTemplate ? t('style.preview.notYet') : t('style.preview.empty') }}
      </p>
    </div>
    <LoadingState v-if="phase === 'preparing' || phase === 'waiting'" :label="busyText()" />
    <template v-if="phase === 'failed'">
      <InfoHint tone="error">{{ t('style.preview.failed') }}</InfoHint>
      <TextButton @click="$emit('retry')">{{ t('style.preview.retry') }}</TextButton>
    </template>
    <InfoHint v-if="follows">{{ t('style.preview.followNote') }}</InfoHint>
  </AppCard>
</template>

<style scoped>
.style-preview__frame {
  display: grid;
  place-items: center;
  justify-self: center;
  inline-size: min(100%, var(--size-frame-vertical));
  aspect-ratio: 9 / 16;
  overflow: hidden;
  border: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface-muted);
}

.style-preview__frame--wide {
  inline-size: 100%;
  aspect-ratio: 16 / 9;
}

.style-preview__video {
  inline-size: 100%;
  block-size: 100%;
  object-fit: contain;
  background: var(--color-scrim);
}

.style-preview__empty {
  padding: var(--space-4);
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
  text-align: center;
}
</style>
