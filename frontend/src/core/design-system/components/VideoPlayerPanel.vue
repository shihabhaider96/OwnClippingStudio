<script setup lang="ts">
import IconButton from './IconButton.vue'

defineProps<{
  /** Id of the title element, for the surrounding dialog's aria-labelledby. */
  titleId: string
  /** What is playing, e.g. "Clip 2". */
  title: string
  /** Address of the video; the player is empty without it. */
  src: string | null
  /** Accessible name of the close button. */
  closeLabel: string
}>()

defineEmits<{
  /** The close button was pressed. */
  (e: 'close'): void
}>()
</script>

<template>
  <div class="player-panel">
    <div class="player-panel__bar">
      <h2 :id="titleId" class="player-panel__title">{{ title }}</h2>
      <IconButton :label="closeLabel" @click="$emit('close')">
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          aria-hidden="true"
        >
          <path d="m6 6 12 12M18 6 6 18" />
        </svg>
      </IconButton>
    </div>
    <video
      v-if="src"
      class="player-panel__video"
      :src="src"
      :aria-label="title"
      controls
      autoplay
      playsinline
    />
  </div>
</template>

<style scoped>
.player-panel {
  display: grid;
  gap: var(--space-3);
  padding: var(--space-4);
  border: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  box-shadow: var(--shadow-lg);
}

.player-panel__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.player-panel__title {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
}

.player-panel__video {
  display: block;
  inline-size: 100%;
  max-block-size: var(--size-media-block-max);
  border-radius: var(--radius-md);
  background: var(--color-scrim);
}
</style>
