<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import AppCard from '@/core/design-system/components/AppCard.vue'
import EmptyState from '@/core/design-system/components/EmptyState.vue'
import VideoThumbnail from '@/core/design-system/components/VideoThumbnail.vue'
import { localFileUrl, type SourceInfo } from '@/core/api/sourceClient'

const props = defineProps<{
  /** The chosen video, or `null` before one is chosen. */
  source: SourceInfo | null
  /**
   * Asks the player to jump to a moment; a new `token` repeats a jump to the same second. With
   * `endSeconds` it also plays from there and pauses at that second.
   */
  seek?: { seconds: number; token: number; endSeconds?: number } | null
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

/** Pauses the player at the end of the moment being played. */
let stopTimer: ReturnType<typeof setTimeout> | undefined
/** The second at which a local file is paused, or `null`. */
let pauseAt: number | null = null

/** Sends a command to the embedded YouTube player. */
function tell(func: string, args: unknown[] = []): void {
  frame.value?.contentWindow?.postMessage(JSON.stringify({ event: 'command', func, args }), '*')
}

/** Pauses a local file once it reaches the end of the moment. */
function onTimeUpdate(): void {
  const player = video.value
  if (!player || pauseAt === null || player.currentTime < pauseAt) return
  pauseAt = null
  player.pause()
}

// `enablejsapi=1` lets the page tell the official player what to do with a message; a local file
// is steered directly. Nothing is downloaded either way.
watch(
  () => props.seek,
  (request) => {
    clearTimeout(stopTimer)
    pauseAt = null
    if (!request) return
    const end = request.endSeconds
    if (video.value) {
      video.value.currentTime = request.seconds
      if (end !== undefined) {
        pauseAt = end
        // The browser may refuse to start by itself; the person can press play.
        void video.value.play()?.catch(() => undefined)
      }
    }
    tell('seekTo', [request.seconds, true])
    if (end !== undefined && frame.value) {
      tell('playVideo')
      stopTimer = setTimeout(() => tell('pauseVideo'), (end - request.seconds) * 1000)
    }
  },
)

onUnmounted(() => clearTimeout(stopTimer))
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
        allow="accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture; fullscreen"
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
        @timeupdate="onTimeUpdate"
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
