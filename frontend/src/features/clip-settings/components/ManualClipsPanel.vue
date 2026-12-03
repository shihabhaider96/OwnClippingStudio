<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import ConfirmDialog from '@/core/design-system/components/ConfirmDialog.vue'
import IconButton from '@/core/design-system/components/IconButton.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import TimeInput from '@/core/design-system/components/TimeInput.vue'
import TimelineRange from '@/core/design-system/components/TimelineRange.vue'
import { formatClipTime } from '@/core/utils/time'
import { MAX_CLIPS, type ClipRange, type ManualClipError } from '../splitMath'

const props = defineProps<{
  /** The clips the person made. */
  clips: ClipRange[]
  /** Length of the whole video in whole seconds. */
  totalSeconds: number
  /** Index of the clip being edited, or `null`. */
  selectedIndex: number | null
  /** The problem of each clip (`null` = fine), same order as `clips`. */
  errors: (ManualClipError | null)[]
}>()

const emit = defineEmits<{
  /** A clip was chosen for editing (the preview jumps to its start). */
  (e: 'select', index: number): void
  /** "Add clip" was pressed. */
  (e: 'add'): void
  /** A clip's start and/or end changed. */
  (e: 'update', index: number, change: Partial<ClipRange>): void
  /** A clip was deleted after the person confirmed. */
  (e: 'remove', index: number): void
}>()

const { t } = useI18n()

/** Index of the clip waiting for delete confirmation, or `null` when no dialog is open. */
const pendingDelete = ref<number | null>(null)

const selected = computed(() =>
  props.selectedIndex === null ? null : props.clips[props.selectedIndex],
)
const selectedError = computed(() =>
  props.selectedIndex === null ? null : props.errors[props.selectedIndex],
)
const atLimit = computed(() => props.clips.length >= MAX_CLIPS)

/** Confirms the pending delete and closes the dialog. */
function confirmDelete(): void {
  if (pendingDelete.value !== null) emit('remove', pendingDelete.value)
  pendingDelete.value = null
}
</script>

<template>
  <div class="manual-clips">
    <p v-if="clips.length === 0" class="manual-clips__empty">
      {{ t('clipSettings.manual.empty') }}
    </p>
    <template v-else>
      <p class="manual-clips__hint">{{ t('clipSettings.manual.seekHint') }}</p>
      <ul class="manual-clips__list">
        <li
          v-for="(clip, index) in clips"
          :key="index"
          class="manual-clips__row"
          :class="{ 'manual-clips__row--selected': index === selectedIndex }"
        >
          <button
            type="button"
            class="manual-clips__pick"
            :aria-pressed="index === selectedIndex"
            :aria-label="
              t('clipSettings.manual.clipLabel', {
                n: index + 1,
                start: formatClipTime(clip.start, totalSeconds),
                end: formatClipTime(clip.end, totalSeconds),
              })
            "
            @click="emit('select', index)"
          >
            {{
              t('clipSettings.list.item', {
                n: index + 1,
                start: formatClipTime(clip.start, totalSeconds),
                end: formatClipTime(clip.end, totalSeconds),
              })
            }}
            <span v-if="errors[index]" class="manual-clips__problem">
              {{ t(`clipSettings.manual.errors.${errors[index]}`) }}
            </span>
          </button>
          <IconButton
            :label="t('clipSettings.manual.deleteLabel', { n: index + 1 })"
            @click="pendingDelete = index"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M4 7h16M10 11v6M14 11v6M6 7l1 12h10l1-12M9 7V4h6v3" />
            </svg>
          </IconButton>
        </li>
      </ul>
    </template>

    <div v-if="selected && selectedIndex !== null" class="manual-clips__editor">
      <h3 class="manual-clips__editing">
        {{ t('clipSettings.manual.editing', { n: selectedIndex + 1 }) }}
      </h3>
      <TimelineRange
        :label="t('clipSettings.manual.timelineLabel', { n: selectedIndex + 1 })"
        :duration="totalSeconds"
        :start="selected.start"
        :end="selected.end"
        @update:start="emit('update', selectedIndex, { start: $event })"
        @update:end="emit('update', selectedIndex, { end: $event })"
      />
      <div class="manual-clips__fields">
        <TimeInput
          :label="t('clipSettings.manual.start')"
          :hint="t('clipSettings.manual.startHint')"
          :model-value="selected.start"
          :max="totalSeconds"
          @update:model-value="emit('update', selectedIndex, { start: $event })"
        />
        <TimeInput
          :label="t('clipSettings.manual.end')"
          :hint="t('clipSettings.manual.endHint')"
          :model-value="selected.end"
          :max="totalSeconds"
          :error="selectedError ? t(`clipSettings.manual.errors.${selectedError}`) : undefined"
          @update:model-value="emit('update', selectedIndex, { end: $event })"
        />
      </div>
    </div>

    <InfoHint v-if="atLimit" tone="warning">
      {{ t('clipSettings.manual.maxReached', { max: MAX_CLIPS }) }}
    </InfoHint>
    <SecondaryButton :disabled="atLimit" @click="emit('add')">
      {{ t('clipSettings.manual.add') }}
    </SecondaryButton>

    <ConfirmDialog
      :open="pendingDelete !== null"
      :title="t('clipSettings.manual.deleteTitle')"
      :message="t('clipSettings.manual.deleteMessage', { n: (pendingDelete ?? 0) + 1 })"
      :confirm-label="t('clipSettings.manual.deleteConfirm')"
      :cancel-label="t('clipSettings.manual.deleteCancel')"
      danger
      @confirm="confirmDelete"
      @cancel="pendingDelete = null"
    />
  </div>
</template>

<style scoped>
.manual-clips {
  display: grid;
  gap: var(--space-3);
  justify-items: start;
}

.manual-clips > * {
  max-width: 100%;
}

.manual-clips__empty,
.manual-clips__hint {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.manual-clips__list {
  display: grid;
  gap: var(--space-2);
  width: 100%;
  padding: 0;
  list-style: none;
}

.manual-clips__row {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding-inline-end: var(--space-2);
  border: var(--border-width-strong) solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
}

.manual-clips__row--selected {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.manual-clips__pick {
  display: grid;
  flex: 1;
  min-height: var(--size-control);
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--color-text);
  font: inherit;
  font-variant-numeric: tabular-nums;
  text-align: start;
  cursor: pointer;
}

.manual-clips__pick:focus-visible {
  outline: var(--focus-ring-width) solid var(--color-focus);
  outline-offset: var(--focus-ring-offset);
}

.manual-clips__problem {
  color: var(--color-danger);
  font-size: var(--font-size-sm);
}

.manual-clips__editor {
  display: grid;
  gap: var(--space-3);
  width: 100%;
}

.manual-clips__editing {
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
}

.manual-clips__fields {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-4);
}
</style>
