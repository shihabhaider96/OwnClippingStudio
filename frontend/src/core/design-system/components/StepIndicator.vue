<script setup lang="ts">
import { useI18n } from 'vue-i18n'

/** One step of the flow. */
export interface StepItem {
  /** Stable key, also used as the route name. */
  key: string
  /** Visible label. */
  label: string
}

defineProps<{
  /** Steps in order, left to right. */
  steps: StepItem[]
  /** Zero-based index of the active step. */
  currentIndex: number
}>()

const { t } = useI18n()
</script>

<template>
  <nav :aria-label="t('steps.label')">
    <ol class="steps">
      <li
        v-for="(step, index) in steps"
        :key="step.key"
        class="step"
        :class="{ 'step--current': index === currentIndex, 'step--done': index < currentIndex }"
        :aria-current="index === currentIndex ? 'step' : undefined"
      >
        <span class="step__dot" aria-hidden="true">{{ index + 1 }}</span>
        <span class="step__label">{{ step.label }}</span>
        <span v-if="index < currentIndex" class="visually-hidden">({{ t('steps.done') }})</span>
      </li>
    </ol>
  </nav>
</template>

<style scoped>
.steps {
  display: flex;
  gap: var(--space-5);
  margin: 0;
  padding: 0;
  list-style: none;
}

.step {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  color: var(--color-text-muted);
}

.step__dot {
  display: grid;
  place-items: center;
  width: var(--size-step-dot);
  height: var(--size-step-dot);
  border: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-pill);
  background: var(--color-surface);
  font-size: var(--font-size-sm);
}

.step--done .step__dot {
  border-color: var(--color-success);
  color: var(--color-success);
}

.step--current {
  color: var(--color-text);
  font-weight: var(--font-weight-semibold);
}

.step--current .step__dot {
  border-color: var(--color-primary);
  background: var(--color-primary);
  color: var(--color-on-primary);
}

/* Narrow windows: only the current step keeps its visible label; the others stay readable by
   screen readers. */
@media (max-width: 40rem) {
  .steps {
    gap: var(--space-3);
  }

  .step:not(.step--current) .step__label {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
}
</style>
