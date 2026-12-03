<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    /** What is being worked on, e.g. "Clip 3 of 10". */
    title: string
    /** Short status text, e.g. "Cutting video…" or "Done". */
    statusLabel: string
    /** Progress from 0 to 100; `null` shows an indeterminate bar (work with unknown length). */
    percent: number | null
    /** Visual tone of the bar. */
    status?: 'running' | 'done' | 'error'
  }>(),
  { status: 'running' },
)

/** The value shown to people and assistive tech, kept inside 0-100. */
const shownPercent = computed(() =>
  props.percent === null ? null : Math.min(100, Math.max(0, Math.round(props.percent))),
)
</script>

<template>
  <article class="progress-card" :class="`progress-card--${status}`">
    <div class="progress-card__row">
      <h3 class="progress-card__title">{{ title }}</h3>
      <p class="progress-card__status">{{ statusLabel }}</p>
    </div>
    <div
      class="progress-card__track"
      role="progressbar"
      :aria-label="title"
      :aria-valuemin="0"
      :aria-valuemax="100"
      :aria-valuenow="shownPercent ?? undefined"
      :aria-valuetext="statusLabel"
    >
      <div
        class="progress-card__bar"
        :class="{ 'progress-card__bar--indeterminate': shownPercent === null }"
        :style="shownPercent === null ? undefined : { inlineSize: `${shownPercent}%` }"
      />
    </div>
    <div v-if="$slots.default" class="progress-card__actions"><slot /></div>
  </article>
</template>

<style scoped>
.progress-card {
  display: grid;
  gap: var(--space-3);
  padding: var(--space-4);
  border: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
}

.progress-card__row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-3);
}

.progress-card__title {
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
}

.progress-card__status {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.progress-card__track {
  overflow: hidden;
  height: var(--size-track);
  border-radius: var(--radius-pill);
  background: var(--color-surface-muted);
}

.progress-card__bar {
  height: 100%;
  border-radius: var(--radius-pill);
  background: var(--color-primary);
  transition: inline-size var(--duration-fast) linear;
}

.progress-card--done .progress-card__bar {
  background: var(--color-success);
}

.progress-card--error .progress-card__bar {
  background: var(--color-danger);
}

.progress-card--error .progress-card__status {
  color: var(--color-danger);
}

.progress-card__bar--indeterminate {
  inline-size: 40%;
  animation: progress-card-slide calc(var(--duration-spin) * 1.5) ease-in-out infinite alternate;
}

.progress-card__actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
}

@keyframes progress-card-slide {
  from {
    transform: translateX(0);
  }
  to {
    transform: translateX(150%);
  }
}
</style>
