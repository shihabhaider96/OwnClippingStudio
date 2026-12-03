<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import { formatClipTime, formatTime } from '@/core/utils/time'
import type { ClipRange } from '../splitMath'

const props = defineProps<{
  /** Every clip that will be made, in order. */
  clips: ClipRange[]
  /** Length of the whole video; decides how times are written. */
  videoSeconds: number
  /** When set, the last clip is shorter than the others and this is its length in seconds. */
  shortLastSeconds?: number | null
}>()

/** How many clips are listed before "N more". */
const SHOWN = 6

const { t } = useI18n()

const shown = computed(() => props.clips.slice(0, SHOWN))
const hidden = computed(() => props.clips.length - shown.value.length)
</script>

<template>
  <section class="clip-range-list" aria-live="polite">
    <h3 class="clip-range-list__title">{{ t('clipSettings.list.title') }}</h3>
    <ol class="clip-range-list__items">
      <li v-for="(clip, index) in shown" :key="index" class="clip-range-list__item">
        {{
          t('clipSettings.list.item', {
            n: index + 1,
            start: formatClipTime(clip.start, videoSeconds),
            end: formatClipTime(clip.end, videoSeconds),
          })
        }}
      </li>
    </ol>
    <p v-if="hidden > 0" class="clip-range-list__more">
      {{ t('clipSettings.list.more', { count: hidden }, hidden) }}
    </p>
    <InfoHint v-if="shortLastSeconds" tone="warning">
      {{ t('clipSettings.list.shortWarning', { length: formatTime(shortLastSeconds) }) }}
    </InfoHint>
  </section>
</template>

<style scoped>
.clip-range-list {
  display: grid;
  gap: var(--space-2);
}

.clip-range-list__title {
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
}

.clip-range-list__items {
  display: grid;
  gap: var(--space-1);
  padding: 0;
  list-style: none;
  font-variant-numeric: tabular-nums;
}

.clip-range-list__more {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
