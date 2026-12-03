<script setup lang="ts">
defineProps<{
  /** The good news, e.g. "Your 4 clips are ready!". */
  title: string
  /** One line with more, e.g. where the clips are saved. */
  message?: string
}>()
</script>

<template>
  <section class="success-banner" role="status">
    <svg
      class="success-banner__icon"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9" />
      <path d="m8 12.5 2.8 2.8L16 9.5" />
    </svg>
    <div class="success-banner__text">
      <h2 class="success-banner__title">{{ title }}</h2>
      <p v-if="message" class="success-banner__message">{{ message }}</p>
    </div>
  </section>
</template>

<style scoped>
.success-banner {
  display: flex;
  align-items: flex-start;
  gap: var(--space-3);
  padding: var(--space-4);
  border: var(--border-width) solid var(--color-success);
  border-radius: var(--radius-md);
  background: var(--color-success-soft);
}

.success-banner__icon {
  flex: none;
  width: var(--size-icon);
  height: var(--size-icon);
  margin-block-start: var(--space-1);
  color: var(--color-success);
}

.success-banner__title {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
}

.success-banner__message {
  font-size: var(--font-size-sm);
  overflow-wrap: anywhere;
}
</style>
