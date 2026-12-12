<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { CaptionLanguage } from '@/core/api/captionClient'
import ChipSelector from '@/core/design-system/components/ChipSelector.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import SwitchField from '@/core/design-system/components/SwitchField.vue'
import { CAPTION_LANGUAGES } from '@/features/captions/captionChoices'

defineProps<{
  /** The language the person's videos are usually in. */
  myLanguage: CaptionLanguage
  /** Offensive words are masked in captions and the `.srt`. */
  hideBadWords: boolean
  /** True while a change is being saved. */
  saving?: boolean
  /** True when the last load or save failed. */
  failed?: boolean
}>()

const emit = defineEmits<{
  /** Another language was chosen. */
  (e: 'language', value: CaptionLanguage): void
  /** "Hide bad words in captions" was switched. */
  (e: 'hide-bad-words', value: boolean): void
}>()

const { t } = useI18n()

const languages = computed(() =>
  CAPTION_LANGUAGES.map((value) => ({ value, label: t(`captions.languages.${value}`) })),
)
</script>

<template>
  <section class="preferences">
    <SectionHeader :level="3" :title="t('settings.preferences.title')" />
    <ChipSelector
      :label="t('settings.preferences.language')"
      :options="languages"
      :model-value="myLanguage"
      :disabled="saving"
      @update:model-value="emit('language', $event)"
    />
    <p class="preferences__hint">{{ t('settings.preferences.languageHint') }}</p>
    <SwitchField
      :model-value="hideBadWords"
      :label="t('settings.preferences.hideBadWords')"
      :hint="t('settings.preferences.hideBadWordsHint')"
      :disabled="saving"
      @update:model-value="emit('hide-bad-words', $event)"
    />
    <InfoHint v-if="failed" tone="error">{{ t('settings.preferences.failed') }}</InfoHint>
  </section>
</template>

<style scoped>
.preferences {
  display: grid;
  gap: var(--space-3);
}

.preferences__hint {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
