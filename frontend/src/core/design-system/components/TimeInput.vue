<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatTime, parseTime } from '@/core/utils/time'
import TextField from './TextField.vue'

const props = withDefaults(
  defineProps<{
    /** Visible label, e.g. "Start". */
    label: string
    /** Current time in whole seconds. */
    modelValue: number
    /** Largest allowed time in seconds (usually the video length); no limit when omitted. */
    max?: number
    /** One helper line under the field. */
    hint?: string
    /** Error from the parent (e.g. "End must be after start"); shown after the field's own errors. */
    error?: string
    /** Disables the field. */
    disabled?: boolean
  }>(),
  { max: undefined, hint: undefined, error: undefined, disabled: false },
)

const emit = defineEmits<{
  /** Fired with the new time in seconds, only when the typed text is a valid time. */
  (e: 'update:modelValue', seconds: number): void
}>()

const { t } = useI18n()

/** What the person is typing; only turned into a number when the field is committed. */
const draft = ref(formatTime(props.modelValue))
const ownError = ref<string | undefined>(undefined)

const shownError = computed(() => ownError.value ?? props.error)

// Keep the text in sync when the value changes from outside (e.g. the timeline was dragged).
watch(
  () => props.modelValue,
  (seconds) => {
    draft.value = formatTime(seconds)
    ownError.value = undefined
  },
)

/**
 * Validates the typed text. A valid time is emitted and shown normalized (`90` becomes
 * `0:01:30`); an invalid one keeps the text so the person can correct it, and nothing is emitted.
 */
function commit(): void {
  const seconds = parseTime(draft.value)
  if (seconds === null) {
    ownError.value = t('timeInput.invalid')
    return
  }
  if (props.max !== undefined && seconds > props.max) {
    ownError.value = t('timeInput.tooLate', { max: formatTime(props.max) })
    return
  }
  ownError.value = undefined
  draft.value = formatTime(seconds)
  emit('update:modelValue', seconds)
}
</script>

<template>
  <TextField
    v-model="draft"
    class="time-input"
    :label="label"
    :hint="hint ?? t('timeInput.hint')"
    :error="shownError"
    :disabled="disabled"
    inputmode="numeric"
    @blur="commit"
    @enter="commit"
  />
</template>

<style scoped>
.time-input {
  max-width: var(--size-field-narrow);
}
</style>
