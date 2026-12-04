<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { MomentSentence } from '@/core/api/momentClient'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import TextButton from '@/core/design-system/components/TextButton.vue'
import TimelineRange from '@/core/design-system/components/TimelineRange.vue'
import { formatTime } from '@/core/utils/time'
import { adjustWindow } from '../momentText'

const props = defineProps<{
  /** All sentences of the video. */
  sentences: MomentSentence[]
  /** First and last sentence of the moment (inclusive). */
  first: number
  last: number
  /** Disables the controls while a change is on its way. */
  disabled?: boolean
}>()

const emit = defineEmits<{
  /** "Apply": the moment should run from sentence `first` to sentence `last`. */
  (e: 'apply', first: number, last: number): void
  /** Hear the chosen range before applying it. */
  (e: 'play', range: { startMs: number; endMs: number }): void
  /** Close without changing anything. */
  (e: 'cancel'): void
}>()

const { t } = useI18n()

/** The sentences the handles can reach, fixed while the adjuster is open. */
const reach = adjustWindow(props.sentences, props.first, props.last)
const offset = reach[0]?.index ?? 0

// The handles sit between sentences: place 0 is before the first reachable one.
const from = ref(props.first - offset)
const to = ref(props.last - offset + 1)

const opening = computed(() => reach[from.value])
const closing = computed(() => reach[to.value - 1])

/** The two times and the length for the places the handles are at. */
function describe(start: number, end: number) {
  const startMs = reach[start]?.startMs ?? reach[reach.length - 1]?.startMs ?? 0
  const endMs = reach[end - 1]?.endMs ?? startMs
  return {
    start: formatTime(startMs / 1000),
    end: formatTime(endMs / 1000),
    length: formatTime(Math.max(0, endMs - startMs) / 1000),
  }
}

/** Plays the chosen sentences in the preview. */
function play(): void {
  if (!opening.value || !closing.value) return
  emit('play', { startMs: opening.value.startMs, endMs: closing.value.endMs })
}
</script>

<template>
  <div class="moment-adjuster">
    <TimelineRange
      v-model:start="from"
      v-model:end="to"
      :label="t('moments.adjust.label')"
      :duration="reach.length"
      :describe="describe"
      :disabled="disabled"
    />
    <p class="moment-adjuster__hint">{{ t('moments.adjust.hint') }}</p>
    <dl class="moment-adjuster__lines">
      <dt>{{ t('moments.adjust.startsWith') }}</dt>
      <dd dir="auto">{{ opening?.text }}</dd>
      <dt>{{ t('moments.adjust.endsWith') }}</dt>
      <dd dir="auto">{{ closing?.text }}</dd>
    </dl>
    <div class="moment-adjuster__actions">
      <TextButton @click="play">{{ t('moments.adjust.play') }}</TextButton>
      <TextButton @click="emit('cancel')">{{ t('moments.adjust.cancel') }}</TextButton>
      <SecondaryButton :disabled="disabled" @click="emit('apply', offset + from, offset + to - 1)">
        {{ t('moments.adjust.apply') }}
      </SecondaryButton>
    </div>
  </div>
</template>

<style scoped>
.moment-adjuster {
  display: grid;
  gap: var(--space-3);
}

.moment-adjuster__hint,
.moment-adjuster__lines dt {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.moment-adjuster__lines {
  display: grid;
  gap: var(--space-1);
  margin: 0;
}

.moment-adjuster__lines dd {
  margin: 0;
}

.moment-adjuster__actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: var(--space-2);
}
</style>
