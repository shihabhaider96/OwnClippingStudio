<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import TextField from '@/core/design-system/components/TextField.vue'

defineProps<{
  /** Disables the field and the Paste button while something is being read. */
  disabled?: boolean
}>()

const emit = defineEmits<{
  /** Fired with the text to check: on Enter, on leaving the field with new text, or after Paste. */
  (e: 'submit', text: string): void
}>()

/** The link text (v-model). */
const text = defineModel<string>({ required: true })

const { t } = useI18n()
const pasteBlocked = ref(false)
/** The text that was last submitted, so leaving the field unchanged does not read it twice. */
let lastSubmitted = ''

/** Emits `value` for checking unless it is empty or was already submitted. */
function check(value: string): void {
  const trimmed = value.trim()
  if (!trimmed || trimmed === lastSubmitted) return
  lastSubmitted = trimmed
  emit('submit', trimmed)
}

/** Checks what is in the field; used by Enter and by leaving the field. */
function submit(): void {
  check(text.value)
}

/**
 * Reads the clipboard and checks the link at once. The pasted value is passed on directly: the
 * v-model prop only updates after the parent re-renders, so `text.value` would still be old.
 * Browsers may refuse clipboard access; then a hint explains the Ctrl+V alternative.
 */
async function pasteFromClipboard(): Promise<void> {
  pasteBlocked.value = false
  let pasted: string
  try {
    pasted = (await navigator.clipboard.readText()).trim()
  } catch {
    pasteBlocked.value = true
    return
  }
  text.value = pasted
  lastSubmitted = ''
  check(pasted)
}
</script>

<template>
  <div class="link-input">
    <TextField
      v-model="text"
      class="link-input__field"
      large
      type="url"
      :label="t('source.linkLabel')"
      :placeholder="t('source.linkPlaceholder')"
      :hint="t('source.linkHint')"
      :error="pasteBlocked ? t('source.pasteBlocked') : undefined"
      :disabled="disabled"
      @blur="submit"
      @enter="submit"
    />
    <SecondaryButton class="link-input__paste" :disabled="disabled" @click="pasteFromClipboard">
      {{ t('source.paste') }}
    </SecondaryButton>
  </div>
</template>

<style scoped>
.link-input {
  display: flex;
  align-items: flex-start;
  gap: var(--space-3);
}

.link-input__field {
  flex: 1;
}

/* Lines the button up with the input, below the label. */
.link-input__paste {
  margin-top: calc(var(--font-size-sm) * var(--line-height-normal) + var(--space-1));
  min-height: calc(var(--size-control) * 1.25);
}
</style>
