<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { moveHandle } from '@/core/utils/range'
import { formatTime } from '@/core/utils/time'

const props = withDefaults(
  defineProps<{
    /** Accessible name of the whole control, e.g. "Clip range". */
    label: string
    /** Length of the whole video in seconds. */
    duration: number
    /** Start of the selected range in seconds. */
    start: number
    /** End of the selected range in seconds. */
    end: number
    /** Smallest allowed clip length in seconds. */
    minLength?: number
    /** Granularity of the handles in seconds. */
    step?: number
    /** Disables both handles. */
    disabled?: boolean
    /**
     * Texts for the two ends and the length when the values are not seconds (for example places
     * between sentences). Defaults to times.
     */
    describe?: (start: number, end: number) => { start: string; end: string; length: string }
  }>(),
  { minLength: 1, step: 1, disabled: false, describe: undefined },
)

const emit = defineEmits<{
  /** Fired with the new start (seconds) after the start handle moved. */
  (e: 'update:start', seconds: number): void
  /** Fired with the new end (seconds) after the end handle moved. */
  (e: 'update:end', seconds: number): void
}>()

const { t } = useI18n()

/** A position in seconds as a percentage of the timeline, for drawing. */
function percentOf(seconds: number): number {
  return props.duration > 0 ? (seconds / props.duration) * 100 : 0
}

const selectionStyle = computed(() => ({
  insetInlineStart: `${percentOf(props.start)}%`,
  inlineSize: `${percentOf(props.end) - percentOf(props.start)}%`,
}))

const texts = computed(
  () =>
    props.describe?.(props.start, props.end) ?? {
      start: formatTime(props.start),
      end: formatTime(props.end),
      length: formatTime(props.end - props.start),
    },
)

/** When both handles sit in the right half, the start handle goes on top so it stays reachable. */
const startRaised = computed(() => percentOf(props.start) > 50)

/**
 * Handles a native range input. The handle is limited so the range can neither invert nor become
 * shorter than `minLength`; the native thumb is snapped back when its value was limited, because
 * Vue does not re-render when the emitted value equals the current prop.
 */
function onInput(handle: 'start' | 'end', event: Event): void {
  const input = event.target as HTMLInputElement
  const next = moveHandle(
    { start: props.start, end: props.end },
    handle,
    Number(input.value),
    props.duration,
    props.minLength,
  )
  input.value = String(next[handle])
  if (next[handle] === props[handle]) return
  if (handle === 'start') emit('update:start', next.start)
  else emit('update:end', next.end)
}
</script>

<template>
  <div class="timeline-range" role="group" :aria-label="label">
    <p class="timeline-range__times">
      <span>{{ texts.start }}</span>
      <span class="timeline-range__length">{{ t('timeline.length', { time: texts.length }) }}</span>
      <span>{{ texts.end }}</span>
    </p>
    <div class="timeline-range__slider">
      <div class="timeline-range__track">
        <div class="timeline-range__selection" :style="selectionStyle" />
      </div>
      <input
        class="timeline-range__input"
        :class="{ 'timeline-range__input--raised': startRaised }"
        type="range"
        min="0"
        :max="duration"
        :step="step"
        :value="start"
        :disabled="disabled"
        :aria-label="t('timeline.start')"
        :aria-valuetext="texts.start"
        @input="onInput('start', $event)"
      />
      <input
        class="timeline-range__input"
        type="range"
        min="0"
        :max="duration"
        :step="step"
        :value="end"
        :disabled="disabled"
        :aria-label="t('timeline.end')"
        :aria-valuetext="texts.end"
        @input="onInput('end', $event)"
      />
    </div>
  </div>
</template>

<style scoped>
.timeline-range {
  display: grid;
  gap: var(--space-2);
}

.timeline-range__times {
  display: flex;
  justify-content: space-between;
  font-size: var(--font-size-sm);
  font-variant-numeric: tabular-nums;
}

.timeline-range__length {
  color: var(--color-text-muted);
}

.timeline-range__slider {
  position: relative;
  height: var(--size-thumb);
}

/* The track is inset by half a thumb because native thumbs travel from thumb/2 to width-thumb/2. */
.timeline-range__track {
  position: absolute;
  inset-block: calc((var(--size-thumb) - var(--size-track)) / 2);
  inset-inline: calc(var(--size-thumb) / 2);
  border-radius: var(--radius-pill);
  background: var(--color-surface-muted);
  border: var(--border-width) solid var(--color-border);
}

.timeline-range__selection {
  position: absolute;
  inset-block: 0;
  background: var(--color-primary);
}

/* Both inputs overlap; only their thumbs receive the pointer. */
.timeline-range__input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  margin: 0;
  background: transparent;
  appearance: none;
  pointer-events: none;
}

.timeline-range__input--raised {
  z-index: 1;
}

.timeline-range__input:focus-visible {
  outline: none;
}

.timeline-range__input::-webkit-slider-runnable-track {
  background: transparent;
}

.timeline-range__input::-moz-range-track {
  background: transparent;
}

.timeline-range__input::-webkit-slider-thumb {
  width: var(--size-thumb);
  height: var(--size-thumb);
  border: var(--border-width-strong) solid var(--color-surface);
  border-radius: var(--radius-pill);
  background: var(--color-primary);
  box-shadow: var(--shadow-sm);
  appearance: none;
  pointer-events: auto;
  cursor: grab;
}

.timeline-range__input::-moz-range-thumb {
  width: var(--size-thumb);
  height: var(--size-thumb);
  box-sizing: border-box;
  border: var(--border-width-strong) solid var(--color-surface);
  border-radius: var(--radius-pill);
  background: var(--color-primary);
  box-shadow: var(--shadow-sm);
  pointer-events: auto;
  cursor: grab;
}

.timeline-range__input:focus-visible::-webkit-slider-thumb {
  outline: var(--focus-ring-width) solid var(--color-focus);
  outline-offset: var(--focus-ring-offset);
}

.timeline-range__input:focus-visible::-moz-range-thumb {
  outline: var(--focus-ring-width) solid var(--color-focus);
  outline-offset: var(--focus-ring-offset);
}

.timeline-range__input:disabled::-webkit-slider-thumb {
  opacity: 0.5;
  cursor: not-allowed;
}

.timeline-range__input:disabled::-moz-range-thumb {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
