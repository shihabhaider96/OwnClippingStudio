<script setup lang="ts">
import VideoThumbnail from './VideoThumbnail.vue'

withDefaults(
  defineProps<{
    /** Clip name, e.g. "Clip 3". */
    title: string
    /** Where the clip comes from, e.g. "0:01:30 – 0:02:00". */
    rangeLabel: string
    /** Processing state; drives the colored dot next to the status text. */
    status: 'queued' | 'processing' | 'done' | 'failed'
    /** Status text in words (color is never the only signal). */
    statusLabel: string
    /** Preview image of the clip, when it exists yet. */
    thumbnailSrc?: string | null
    /** Clip length in seconds, shown on the thumbnail. */
    durationSeconds?: number
  }>(),
  { thumbnailSrc: null, durationSeconds: undefined },
)
</script>

<template>
  <article class="clip-list-item">
    <div class="clip-list-item__thumbnail">
      <VideoThumbnail
        :src="thumbnailSrc"
        :alt="title"
        :duration-seconds="durationSeconds"
        orientation="portrait"
      />
    </div>
    <div class="clip-list-item__text">
      <h3 class="clip-list-item__title">{{ title }}</h3>
      <p class="clip-list-item__range">{{ rangeLabel }}</p>
      <p class="clip-list-item__status" :class="`clip-list-item__status--${status}`">
        <span class="clip-list-item__dot" aria-hidden="true" />
        {{ statusLabel }}
      </p>
    </div>
    <div v-if="$slots.actions" class="clip-list-item__actions"><slot name="actions" /></div>
  </article>
</template>

<style scoped>
.clip-list-item {
  display: flex;
  align-items: center;
  gap: var(--space-4);
  padding: var(--space-3);
  border: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
}

.clip-list-item__thumbnail {
  flex: none;
  width: calc(var(--size-thumbnail-sm) / 2);
}

.clip-list-item__text {
  flex: 1;
  min-width: 0;
}

.clip-list-item__title {
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
}

.clip-list-item__range {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
  font-variant-numeric: tabular-nums;
}

.clip-list-item__status {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--font-size-sm);
}

.clip-list-item__dot {
  width: var(--space-2);
  height: var(--space-2);
  border-radius: var(--radius-pill);
  background: var(--color-text-muted);
}

.clip-list-item__status--processing .clip-list-item__dot {
  background: var(--color-primary);
}

.clip-list-item__status--done .clip-list-item__dot {
  background: var(--color-success);
}

.clip-list-item__status--failed {
  color: var(--color-danger);
}

.clip-list-item__status--failed .clip-list-item__dot {
  background: var(--color-danger);
}

.clip-list-item__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
}
</style>
