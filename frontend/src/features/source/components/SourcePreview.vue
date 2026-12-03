<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import AppCard from '@/core/design-system/components/AppCard.vue'
import EmptyState from '@/core/design-system/components/EmptyState.vue'
import VideoThumbnail from '@/core/design-system/components/VideoThumbnail.vue'
import { localFileUrl, type SourceInfo } from '@/core/api/sourceClient'

const props = defineProps<{
  /** The chosen video, or `null` before one is chosen. */
  source: SourceInfo | null
  /** Asks the player to jump to a moment; a new `token` repeats a jump to the same second. */
  seek?: { seconds: number; token: number } | null
}>()

const { t } = useI18n()

/**
 * YouTube's official embedded player (privacy-friendly domain). The video is streamed by
 * YouTube inside the iframe, so nothing is downloaded to this PC.
 */
const embedUrl = computed(() =>
  props.source?.youtubeVideoId
    ? `https://www.youtube-nocookie.com/embed/${encodeURIComponent(props.source.youtubeVideoId)}?enablejsapi=1`
    : null,
)

const frame = ref<HTMLIFrameElement | null>(null)
const video = ref<HTMLVideoElement | null>(null)

// `enablejsapi=1` lets the page tell the official player to seek with a message; a local file is
// seeked directly. Nothing is downloaded either way.
watch(
  () => props.seek,
  (request) => {
    if (!request) return
    if (video.value) video.value.currentTime = request.seconds
    frame.value?.contentWindow?.postMessage(
      JSON.stringify({ event: 'command', func: 'seekTo', args: [request.seconds, true] }),
      '*',
    )
  },
)
</script>

<template>
  <EmptyState
    v-if="!source"
    :title="t('source.preview.title')"
    :description="t('source.preview.empty')"
  />
  <AppCard v-else elevated class="source-preview">
    <div class="source-preview__frame">
      <iframe
        v-if="embedUrl"
        ref="frame"
        class="source-preview__media"
        :src="embedUrl"
        :title="t('source.preview.embedTitle', { title: source.title })"
        allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; fullscreen"
        allowfullscreen
        referrerpolicy="strict-origin-when-cross-origin"
      />
      <video
        v-else-if="source.kind === 'file'"
        ref="video"
        class="source-preview__media"
        controls
        preload="metadata"
        :src="localFileUrl(source.id)"
        :aria-label="source.title"
      />
      <VideoThumbnail
        v-else
        class="source-preview__media"
        :src="source.thumbnailUrl"
        :alt="source.title"
      />
    </div>
    <p v-if="!embedUrl && source.kind === 'link'" class="source-preview__note">
      {{ t('source.preview.noPlayer') }}
    </p>
  </AppCard>
</template>

<style scoped>
.source-preview__frame {
  position: relative;
  overflow: hidden;
  aspect-ratio: 16 / 9;
  border-radius: var(--radius-md);
  background: var(--color-scrim);
}

.source-preview__media {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  border: 0;
}

.source-preview__note {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
