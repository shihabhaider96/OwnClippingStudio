<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { formatTime } from '@/core/utils/time'

const props = withDefaults(
  defineProps<{
    /** Image address; a calm placeholder is shown when missing or when the image fails to load. */
    src?: string | null
    /** Describes the video for screen readers (usually its title). */
    alt: string
    /** Video length in seconds; shown as a badge when given. */
    durationSeconds?: number
    /** Landscape (16:9) for source videos, portrait (9:16) for vertical clips. */
    orientation?: 'landscape' | 'portrait'
  }>(),
  { src: null, durationSeconds: undefined, orientation: 'landscape' },
)

/** True after the browser failed to load `src`, so we fall back to the placeholder. */
const failed = ref(false)
const showImage = computed(() => Boolean(props.src) && !failed.value)

watch(
  () => props.src,
  () => {
    failed.value = false
  },
)
</script>

<template>
  <div class="video-thumbnail" :class="`video-thumbnail--${orientation}`">
    <img
      v-if="showImage"
      class="video-thumbnail__image"
      :src="src ?? undefined"
      :alt="alt"
      @error="failed = true"
    />
    <div v-else class="video-thumbnail__placeholder" role="img" :aria-label="alt">
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="1.75"
        aria-hidden="true"
      >
        <rect x="3" y="5" width="18" height="14" rx="2" />
        <path d="m10 9.5 5 2.5-5 2.5z" />
      </svg>
    </div>
    <span v-if="durationSeconds !== undefined" class="video-thumbnail__duration">
      {{ formatTime(durationSeconds) }}
    </span>
  </div>
</template>

<style scoped>
.video-thumbnail {
  position: relative;
  overflow: hidden;
  border-radius: var(--radius-md);
  background: var(--color-surface-muted);
}

.video-thumbnail--landscape {
  aspect-ratio: 16 / 9;
}

.video-thumbnail--portrait {
  aspect-ratio: 9 / 16;
}

.video-thumbnail__image {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.video-thumbnail__placeholder {
  display: grid;
  place-items: center;
  width: 100%;
  height: 100%;
  color: var(--color-text-muted);
}

.video-thumbnail__placeholder svg {
  width: 25%;
  max-width: var(--size-spinner);
  min-width: var(--size-icon);
}

.video-thumbnail__duration {
  position: absolute;
  inset-block-end: var(--space-1);
  inset-inline-end: var(--space-1);
  padding: 0 var(--space-2);
  border-radius: var(--radius-sm);
  background: var(--color-scrim);
  color: var(--color-on-scrim);
  font-size: var(--font-size-xs);
  font-variant-numeric: tabular-nums;
}
</style>
