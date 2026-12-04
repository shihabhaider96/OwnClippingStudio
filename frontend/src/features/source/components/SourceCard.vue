<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AppCard from '@/core/design-system/components/AppCard.vue'
import TextButton from '@/core/design-system/components/TextButton.vue'
import VideoThumbnail from '@/core/design-system/components/VideoThumbnail.vue'
import type { SourceInfo } from '@/core/api/sourceClient'
import { formatBytes } from '@/core/utils/bytes'
import { formatTime } from '@/core/utils/time'

const props = defineProps<{
  /** The chosen video. */
  source: SourceInfo
}>()

defineEmits<{
  /** Fired when the person wants to pick a different video. */
  (e: 'change'): void
}>()

const { t } = useI18n()

/** The channel of a link video; local files show their own details instead. */
const origin = computed(() =>
  props.source.kind === 'link' && props.source.channel
    ? t('source.channel', { channel: props.source.channel })
    : null,
)

/** Title: the file name with its extension for a local file, the video title for a link. */
const heading = computed(() =>
  props.source.kind === 'file' ? (props.source.fileName ?? props.source.title) : props.source.title,
)

/** Picture size such as "1920×1080", when known. */
const resolution = computed(() =>
  props.source.width && props.source.height
    ? t('source.resolution', { width: props.source.width, height: props.source.height })
    : null,
)

/** Live state text; empty for a normal video. */
const liveLabel = computed(() =>
  props.source.liveStatus === 'not_live' ? null : t(`source.live.${props.source.liveStatus}`),
)

/** Says why "Next" stays off when the length is the reason (live streams explain themselves). */
const lengthProblem = computed(() => {
  const { isClippable, liveStatus, durationSeconds } = props.source
  if (isClippable || (liveStatus !== 'not_live' && liveStatus !== 'was_live')) return null
  return durationSeconds === null ? t('source.unknownLength') : t('source.tooShort')
})
</script>

<template>
  <AppCard class="source-card">
    <div class="source-card__body">
      <div class="source-card__thumbnail">
        <VideoThumbnail
          :src="source.thumbnailUrl"
          :alt="source.title"
          :duration-seconds="source.durationSeconds ?? undefined"
        />
      </div>
      <div class="source-card__text">
        <h2 class="source-card__title" :title="source.filePath ?? undefined">{{ heading }}</h2>
        <p v-if="origin" class="source-card__meta">{{ origin }}</p>
        <p v-if="source.kind === 'file' && resolution" class="source-card__meta">
          {{ t('source.resolutionLabel') }} {{ resolution }}
        </p>
        <p v-if="source.kind === 'file' && source.fileSizeBytes !== null" class="source-card__meta">
          {{ t('source.sizeLabel') }} {{ formatBytes(source.fileSizeBytes) }}
        </p>
        <p v-if="source.durationSeconds !== null" class="source-card__meta">
          {{ t('source.durationLabel') }} {{ formatTime(source.durationSeconds) }}
        </p>
        <p
          v-if="source.kind === 'file' && source.folder"
          class="source-card__meta source-card__folder"
          :title="source.filePath ?? undefined"
        >
          {{ t('source.folderLabel') }} {{ source.folder }}
        </p>
        <p v-if="liveLabel" class="source-card__warning">{{ liveLabel }}</p>
        <p v-if="lengthProblem" class="source-card__warning">{{ lengthProblem }}</p>
      </div>
    </div>
    <div class="source-card__actions">
      <TextButton @click="$emit('change')">{{ t('source.chooseAnother') }}</TextButton>
    </div>
  </AppCard>
</template>

<style scoped>
.source-card__body {
  display: flex;
  gap: var(--space-4);
  align-items: flex-start;
}

.source-card__thumbnail {
  flex: none;
  width: calc(var(--size-thumbnail-sm) * 1.5);
}

.source-card__text {
  min-width: 0;
}

.source-card__title {
  font-size: var(--font-size-lg);
  line-height: var(--line-height-tight);
  overflow-wrap: anywhere;
}

.source-card__meta {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
  font-variant-numeric: tabular-nums;
}

.source-card__folder {
  overflow-wrap: anywhere;
}

.source-card__warning {
  margin-top: var(--space-1);
  color: var(--color-warning);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
}

.source-card__actions {
  display: flex;
  justify-content: flex-end;
}
</style>
