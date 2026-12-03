<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import ChipSelector from '@/core/design-system/components/ChipSelector.vue'
import NumberStepper from '@/core/design-system/components/NumberStepper.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import TimeInput from '@/core/design-system/components/TimeInput.vue'
import { MAX_CLIPS } from '../splitMath'

const props = defineProps<{
  /** Length of the whole video in whole seconds. */
  totalSeconds: number
  /** Chosen clip length in seconds. */
  lengthSeconds: number
  /** True while the "Custom" chip is chosen. */
  customLength: boolean
  /** Preset lengths that are shorter than the video. */
  lengthChips: number[]
  /** Chosen number of clips. */
  clipCount: number
  /** Preset counts that fit. */
  countChips: number[]
  /** Most clips that fit (never above 100). */
  maxClips: number
  /** Where the first clip begins, in seconds. */
  startFrom: number
}>()

const emit = defineEmits<{
  /** A length chip was chosen: seconds, or `'custom'`. */
  (e: 'choose-length', choice: number | 'custom'): void
  /** A custom length was typed (seconds). */
  (e: 'custom-length', seconds: number): void
  /** The number of clips changed. */
  (e: 'count', count: number): void
  /** "Use all" was pressed. */
  (e: 'use-all'): void
  /** The start point changed (seconds). */
  (e: 'start-from', seconds: number): void
}>()

const { t } = useI18n()

const lengthOptions = computed(() => [
  ...props.lengthChips.map((seconds) => ({
    value: seconds as number | string,
    label: t('clipSettings.auto.lengthOption', { seconds }),
  })),
  { value: 'custom' as number | string, label: t('clipSettings.auto.custom') },
])
const countOptions = computed(() =>
  props.countChips.map((count) => ({ value: count, label: String(count) })),
)
const chosenLength = computed(() => (props.customLength ? 'custom' : props.lengthSeconds))

/** Forwards a chip choice (the group yields numbers and the word `custom`). */
function onLength(value: number | string): void {
  emit('choose-length', value === 'custom' ? 'custom' : Number(value))
}
</script>

<template>
  <div class="auto-split">
    <section class="auto-split__group">
      <SectionHeader
        :title="t('clipSettings.auto.lengthLabel')"
        :description="t('clipSettings.auto.lengthHint')"
      />
      <ChipSelector
        :label="t('clipSettings.auto.lengthLabel')"
        :options="lengthOptions"
        :model-value="chosenLength"
        @update:model-value="onLength"
      />
      <TimeInput
        v-if="customLength"
        :label="t('clipSettings.auto.customLabel')"
        :hint="t('clipSettings.auto.customHint')"
        :model-value="lengthSeconds"
        :max="totalSeconds"
        @update:model-value="emit('custom-length', $event)"
      />
    </section>

    <section class="auto-split__group">
      <SectionHeader
        :title="t('clipSettings.auto.countLabel')"
        :description="t('clipSettings.auto.countHint')"
      />
      <ChipSelector
        v-if="countOptions.length > 0"
        :label="t('clipSettings.auto.countLabel')"
        :options="countOptions"
        :model-value="clipCount"
        @update:model-value="emit('count', $event)"
      />
      <div class="auto-split__stepper">
        <NumberStepper
          :label="t('clipSettings.auto.stepperLabel')"
          :model-value="clipCount"
          :min="1"
          :max="Math.max(1, maxClips)"
          :hint="
            maxClips >= MAX_CLIPS ? t('clipSettings.auto.limit', { max: MAX_CLIPS }) : undefined
          "
          @update:model-value="emit('count', $event)"
        />
        <SecondaryButton :disabled="clipCount >= maxClips" @click="emit('use-all')">
          {{ t('clipSettings.auto.useAll', { count: maxClips }) }}
        </SecondaryButton>
      </div>
    </section>

    <details class="auto-split__advanced">
      <summary class="auto-split__summary">{{ t('clipSettings.auto.advanced') }}</summary>
      <TimeInput
        :label="t('clipSettings.auto.startLabel')"
        :hint="t('clipSettings.auto.startHint')"
        :model-value="startFrom"
        :max="Math.max(0, totalSeconds - 1)"
        @update:model-value="emit('start-from', $event)"
      />
    </details>
  </div>
</template>

<style scoped>
.auto-split,
.auto-split__group {
  display: grid;
  gap: var(--space-4);
}

.auto-split__group {
  gap: var(--space-3);
}

.auto-split__stepper {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: var(--space-4);
}

.auto-split__advanced {
  display: grid;
  gap: var(--space-3);
}

.auto-split__summary {
  min-height: var(--size-control-sm);
  font-weight: var(--font-weight-semibold);
  cursor: pointer;
}

.auto-split__summary:focus-visible {
  outline: var(--focus-ring-width) solid var(--color-focus);
  outline-offset: var(--focus-ring-offset);
}

.auto-split__advanced[open] > .auto-split__summary {
  margin-bottom: var(--space-3);
}
</style>
