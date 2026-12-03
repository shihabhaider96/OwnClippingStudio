<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import ErrorState from '@/core/design-system/components/ErrorState.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import type { SourceErrorCode } from '../sourceStore'

const props = defineProps<{
  /** What went wrong. */
  code: SourceErrorCode
  /** Raw technical message, shown under "Technical details". */
  detail: string
  /** True while yt-dlp is being updated. */
  updating?: boolean
}>()

defineEmits<{
  /** Fired by "Try again". */
  (e: 'retry'): void
  /** Fired by "Update yt-dlp". */
  (e: 'update'): void
}>()

const { t } = useI18n()

/** Problems that a second attempt can solve (connection or a one-off failure). */
const canRetry = computed(() =>
  ['no_internet', 'unknown', 'backend_unreachable', 'update_failed', 'not_started'].includes(
    props.code,
  ),
)
const canUpdate = computed(() => props.code === 'ytdlp_outdated')
</script>

<template>
  <ErrorState
    :title="t(`source.errors.${code}.title`)"
    :description="t(`source.errors.${code}.fix`)"
  >
    <SecondaryButton v-if="canUpdate" :disabled="updating" @click="$emit('update')">
      {{ updating ? t('source.errors.updating') : t('source.errors.updateYtDlp') }}
    </SecondaryButton>
    <SecondaryButton v-if="canRetry" @click="$emit('retry')">
      {{ t('source.errors.tryAgain') }}
    </SecondaryButton>
    <details v-if="detail" class="source-error__details">
      <summary>{{ t('source.errors.technicalDetails') }}</summary>
      <p class="source-error__text">{{ detail }}</p>
    </details>
  </ErrorState>
</template>

<style scoped>
.source-error__details {
  flex-basis: 100%;
  font-size: var(--font-size-sm);
}

.source-error__text {
  margin-top: var(--space-2);
  font-family: var(--font-family-mono);
  overflow-wrap: anywhere;
}
</style>
