<script setup lang="ts">
import VideoThumbnail from './VideoThumbnail.vue'

withDefaults(
  defineProps<{
    /** Clip name, e.g. "Clip 3". */
    title: string
    /** Picture of the clip, when there is one. */
    thumbnailSrc?: string | null
    /** Clip length in seconds, shown on the picture. */
    durationSeconds?: number
    /** Short detail line, e.g. "0:00:30 – 0:01:00 · 12.4 MB". */
    detail?: string
    /** `ready` can be played; the others show their status text and cannot. */
    state?: 'ready' | 'failed' | 'missing'
    /** Status text for the states that are not `ready` (color is never the only signal). */
    statusLabel?: string
    /** Accessible name of the play button, e.g. "Play clip 3". */
    playLabel: string
  }>(),
  {
    thumbnailSrc: null,
    durationSeconds: undefined,
    detail: '',
    state: 'ready',
    statusLabel: '',
  },
)

defineEmits<{
  /** The picture was pressed: play the clip. Only fired for a ready clip. */
  (e: 'play'): void
}>()
</script>

<template>
  <article class="clip-card" :class="`clip-card--${state}`">
    <button
      v-if="state === 'ready'"
      type="button"
      class="clip-card__play"
      :aria-label="playLabel"
      @click="$emit('play')"
    >
      <VideoThumbnail
        :src="thumbnailSrc"
        :alt="title"
        :duration-seconds="durationSeconds"
        orientation="portrait"
      />
      <span class="clip-card__play-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.5v13l11-6.5z" /></svg>
      </span>
    </button>
    <div v-else class="clip-card__still">
      <VideoThumbnail
        :src="null"
        :alt="title"
        :duration-seconds="durationSeconds"
        orientation="portrait"
      />
    </div>
    <div class="clip-card__text">
      <h3 class="clip-card__title">{{ title }}</h3>
      <p v-if="detail" class="clip-card__detail">{{ detail }}</p>
      <p v-if="state !== 'ready' && statusLabel" class="clip-card__status">{{ statusLabel }}</p>
    </div>
    <div v-if="$slots.default" class="clip-card__actions"><slot /></div>
  </article>
</template>

<style scoped>
.clip-card {
  display: grid;
  align-content: start;
  gap: var(--space-3);
  padding: var(--space-3);
  border: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
}

.clip-card--failed {
  border-color: var(--color-danger);
}

.clip-card__play {
  position: relative;
  display: block;
  padding: 0;
  border: 0;
  border-radius: var(--radius-md);
  background: none;
  cursor: pointer;
}

.clip-card__play:focus-visible {
  outline: var(--focus-ring-width) solid var(--color-focus);
  outline-offset: var(--focus-ring-offset);
}

.clip-card__play-icon {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  color: var(--color-on-scrim);
  opacity: 0;
  transition: opacity var(--duration-fast) linear;
}

.clip-card__play-icon svg {
  width: var(--size-control);
  height: var(--size-control);
  padding: var(--space-2);
  border-radius: var(--radius-pill);
  background: var(--color-scrim);
}

.clip-card__play:hover .clip-card__play-icon,
.clip-card__play:focus-visible .clip-card__play-icon {
  opacity: 1;
}

.clip-card__still {
  opacity: 0.6;
}

.clip-card__title {
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
}

.clip-card__detail {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
  font-variant-numeric: tabular-nums;
}

.clip-card__status {
  font-size: var(--font-size-sm);
}

.clip-card--failed .clip-card__status {
  color: var(--color-danger);
}

.clip-card__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
}

/* A label that needs two lines on a narrow card still lines up with the others. */
.clip-card__actions :slotted(button) {
  text-align: start;
}
</style>
