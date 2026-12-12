<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ClipCaptions } from '@/core/api/captionClient'
import ChipSelector from '@/core/design-system/components/ChipSelector.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import TextButton from '@/core/design-system/components/TextButton.vue'
import TextField from '@/core/design-system/components/TextField.vue'
import TimeInput from '@/core/design-system/components/TimeInput.vue'
import { formatTime } from '@/core/utils/time'
import type { CaptionErrorCode } from '../captionStore'
import CaptionLineItem from './CaptionLineItem.vue'

/** The most characters of one line. */
const MAX_LINE_LENGTH = 200

const props = defineProps<{
  /** Id of the title element, so the surrounding dialog can reference it. */
  titleId: string
  /** The current clips with their lines. */
  clips: ClipCaptions[]
  /** Why the last change failed. */
  error?: CaptionErrorCode | null
  /**
   * Stores one change: `index` is `null` for a new line, blank text deletes.
   * Resolves to true when it was stored.
   */
  save: (
    clipNumber: number,
    index: number | null,
    text: string,
    startMs: number,
  ) => Promise<boolean>
  /** "Hide bad words in captions" is on. */
  hideBadWords?: boolean
  /** Shows (`true`) or masks again one offensive word; resolves to true when it was stored. */
  uncensor?: (clipNumber: number, word: string, show: boolean) => Promise<boolean>
}>()

defineEmits<{
  /** "Done" or Escape. */
  (e: 'close'): void
}>()

const { t } = useI18n()

/** The line being edited; `index` is `null` for a new one. */
interface Editing {
  index: number | null
  text: string
  /** Start in whole seconds, as the time field shows it. */
  seconds: number
  /** The exact start of the line before editing. */
  startMs: number
}

const clipNumber = ref(1)
const editing = ref<Editing | null>(null)
const saving = ref(false)

const clip = computed(
  () => props.clips.find((item) => item.clipNumber === clipNumber.value) ?? props.clips[0],
)
const clipOptions = computed(() =>
  props.clips.map((item) => ({
    value: item.clipNumber,
    label: t('captions.editor.clip', { clip: item.clipNumber }),
  })),
)

// Another clip has other lines.
watch(clipNumber, () => (editing.value = null))

/** Opens a line for editing. */
function editLine(index: number): void {
  const line = clip.value?.lines[index]
  if (!line) return
  editing.value = {
    index,
    text: line.text,
    seconds: Math.floor(line.startMs / 1000),
    startMs: line.startMs,
  }
}

/** Opens an empty line that starts where the last one ends. */
function addLine(): void {
  const last = clip.value?.lines.at(-1)
  const longest = Math.max(0, Math.floor((clip.value?.lengthMs ?? 0) / 1000) - 1)
  const seconds = Math.min(longest, Math.ceil((last?.endMs ?? 0) / 1000))
  editing.value = { index: null, text: '', seconds, startMs: seconds * 1000 }
}

/** Sends one change and closes the line when it was stored. */
async function store(index: number | null, text: string, startMs: number): Promise<void> {
  if (!clip.value || saving.value) return
  saving.value = true
  try {
    if (await props.save(clip.value.clipNumber, index, text, startMs)) editing.value = null
  } finally {
    saving.value = false
  }
}

/** Saves the open line; an unchanged time keeps the exact start of the line. */
function saveLine(): void {
  const current = editing.value
  if (!current || current.text.trim() === '') return
  const unchanged = current.seconds === Math.floor(current.startMs / 1000)
  void store(current.index, current.text, unchanged ? current.startMs : current.seconds * 1000)
}

/** Flips one masked word of the shown clip between hidden and shown. */
function flipWord(word: string, show: boolean): void {
  if (clip.value && props.uncensor) void props.uncensor(clip.value.clipNumber, word, show)
}

/** Deletes the open line. */
function deleteLine(): void {
  const current = editing.value
  if (current && current.index !== null) void store(current.index, '', current.startMs)
}
</script>

<template>
  <div class="caption-editor">
    <header class="caption-editor__header">
      <h2 :id="titleId" class="caption-editor__title">{{ t('captions.editor.title') }}</h2>
      <SecondaryButton @click="$emit('close')">{{ t('captions.editor.done') }}</SecondaryButton>
    </header>
    <ChipSelector
      v-if="clips.length > 1"
      v-model="clipNumber"
      :label="t('captions.editor.clips')"
      :options="clipOptions"
    />
    <InfoHint v-if="error" tone="error">{{ t(`captions.errors.${error}`) }}</InfoHint>
    <InfoHint v-if="clip && clip.lines.length === 0">{{ t('captions.editor.empty') }}</InfoHint>
    <ul v-if="clip && clip.lines.length > 0" class="caption-editor__lines">
      <li v-for="(line, index) in clip.lines" :key="`${line.startMs}-${index}`">
        <CaptionLineItem
          :time-label="formatTime(line.startMs / 1000)"
          :text="line.text"
          :selected="editing?.index === index"
          :disabled="saving"
          @select="editLine(index)"
        />
      </li>
    </ul>
    <section
      v-if="hideBadWords && clip && clip.maskedWords.length > 0"
      class="caption-editor__masked"
      :aria-label="t('captions.editor.badWords')"
    >
      <p class="caption-editor__hint">{{ t('captions.editor.badWordsHint') }}</p>
      <div class="caption-editor__actions">
        <SecondaryButton
          v-for="item in clip.maskedWords"
          :key="item.word"
          :aria-pressed="item.uncensored ? 'true' : 'false'"
          @click="flipWord(item.word, !item.uncensored)"
        >
          {{
            item.uncensored
              ? t('captions.editor.hide', { word: item.word })
              : t('captions.editor.show', { word: item.shown })
          }}
        </SecondaryButton>
      </div>
    </section>
    <div v-if="editing" class="caption-editor__form">
      <TextField
        v-model="editing.text"
        :label="t('captions.editor.text')"
        :hint="t('captions.editor.textHint')"
        :maxlength="MAX_LINE_LENGTH"
        :disabled="saving"
        @enter="saveLine"
      />
      <TimeInput
        v-model="editing.seconds"
        :label="t('captions.editor.start')"
        :max="Math.floor((clip?.lengthMs ?? 0) / 1000)"
        :disabled="saving"
      />
      <div class="caption-editor__actions">
        <SecondaryButton :disabled="saving || editing.text.trim() === ''" @click="saveLine">
          {{ t('captions.editor.save') }}
        </SecondaryButton>
        <TextButton v-if="editing.index !== null" danger :disabled="saving" @click="deleteLine">
          {{ t('captions.editor.delete') }}
        </TextButton>
        <TextButton :disabled="saving" @click="editing = null">
          {{ t('captions.editor.cancel') }}
        </TextButton>
      </div>
    </div>
    <div v-else class="caption-editor__actions">
      <SecondaryButton :disabled="!clip" @click="addLine">
        {{ t('captions.editor.add') }}
      </SecondaryButton>
    </div>
  </div>
</template>

<style scoped>
.caption-editor__masked {
  display: grid;
  gap: var(--space-2);
}

.caption-editor__hint {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

/* Only the lines scroll, so the field of the chosen line is always in view. */
.caption-editor {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  inline-size: 100%;
  max-block-size: var(--size-dialog-block-max);
  overflow-y: auto;
  padding: var(--space-5);
  border: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  color: var(--color-text);
  box-shadow: var(--shadow-lg);
}

.caption-editor__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
}

.caption-editor__title {
  font-size: var(--font-size-lg);
  line-height: var(--line-height-tight);
}

.caption-editor__lines {
  display: grid;
  flex: 0 1 auto;
  align-content: start;
  gap: var(--space-2);
  min-block-size: calc(var(--size-control) * 3);
  overflow-y: auto;
  margin: 0;
  padding: var(--focus-ring-width);
  list-style: none;
}

.caption-editor__form {
  display: grid;
  gap: var(--space-3);
  padding-block-start: var(--space-3);
  border-block-start: var(--border-width) solid var(--color-border);
}

.caption-editor__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
</style>
