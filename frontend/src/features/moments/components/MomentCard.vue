<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Moment, MomentSentence } from '@/core/api/momentClient'
import CheckField from '@/core/design-system/components/CheckField.vue'
import TextButton from '@/core/design-system/components/TextButton.vue'
import { formatClipTime, formatTime } from '@/core/utils/time'
import CategoryTag from './CategoryTag.vue'
import MomentAdjuster from './MomentAdjuster.vue'

const props = defineProps<{
  /** The moment to show. */
  moment: Moment
  /** Length of the whole video, which decides how times are written. */
  videoSeconds: number
  /** Sentences of the video, needed while adjusting. */
  sentences: MomentSentence[]
  /** True while this card shows its adjuster. */
  adjusting?: boolean
  /** Disables the box and "Adjust". */
  disabled?: boolean
}>()

const emit = defineEmits<{
  /** The box was ticked or unticked. */
  (e: 'toggle', selected: boolean): void
  /** The card was clicked: play this range in the preview. */
  (e: 'play', range: { startMs: number; endMs: number }): void
  /** Open or close the adjuster. */
  (e: 'adjust', open: boolean): void
  /** New first and last sentence. */
  (e: 'apply', first: number, last: number): void
}>()

const { t } = useI18n()

const range = computed(() => {
  const start = formatClipTime(props.moment.startMs / 1000, props.videoSeconds)
  const end = formatClipTime(props.moment.endMs / 1000, props.videoSeconds)
  return t('moments.card.range', { start, end })
})
const length = computed(() => formatTime((props.moment.endMs - props.moment.startMs) / 1000))
</script>

<template>
  <article class="moment-card" :class="{ 'moment-card--selected': moment.selected }">
    <CheckField
      :model-value="moment.selected"
      :label="t('moments.card.use', { title: moment.title })"
      hide-label
      :disabled="disabled"
      @update:model-value="emit('toggle', $event)"
    />
    <div class="moment-card__body">
      <button
        type="button"
        class="moment-card__play"
        :aria-label="t('moments.card.play', { title: moment.title })"
        @click="emit('play', moment)"
      >
        <span class="moment-card__title" dir="auto">{{ moment.title }}</span>
        <span class="moment-card__facts">
          <CategoryTag :category="moment.category" />
          <span>{{ range }}</span>
          <span>{{ t('moments.card.length', { time: length }) }}</span>
          <span class="moment-card__score">{{
            t('moments.card.score', { score: moment.score })
          }}</span>
        </span>
        <span class="moment-card__hook" dir="auto">{{ moment.hook }}</span>
        <span class="moment-card__words" dir="auto">{{
          t('moments.card.firstWords', { words: moment.firstWords })
        }}</span>
      </button>
      <MomentAdjuster
        v-if="adjusting && sentences.length > 0"
        :sentences="sentences"
        :first="moment.first"
        :last="moment.last"
        :disabled="disabled"
        @apply="(first, last) => emit('apply', first, last)"
        @play="emit('play', $event)"
        @cancel="emit('adjust', false)"
      />
      <div v-else class="moment-card__actions">
        <TextButton :disabled="disabled" @click="emit('adjust', true)">
          {{ t('moments.card.adjust') }}
        </TextButton>
      </div>
    </div>
  </article>
</template>

<style scoped>
.moment-card {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  padding: var(--space-3);
  border: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
}

.moment-card--selected {
  border-color: var(--color-primary);
}

.moment-card__body {
  display: grid;
  flex: 1;
  gap: var(--space-2);
  min-width: 0;
}

.moment-card__play {
  display: grid;
  gap: var(--space-2);
  padding: var(--space-1);
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--color-text);
  font: inherit;
  text-align: start;
  cursor: pointer;
}

.moment-card__play:hover {
  background: var(--color-surface-muted);
}

.moment-card__title {
  font-weight: var(--font-weight-semibold);
}

.moment-card__facts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
  font-size: var(--font-size-sm);
  font-variant-numeric: tabular-nums;
}

.moment-card__score {
  font-weight: var(--font-weight-semibold);
}

.moment-card__words {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.moment-card__actions {
  display: flex;
  justify-content: flex-end;
}
</style>
