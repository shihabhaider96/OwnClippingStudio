<script setup lang="ts">
withDefaults(
  defineProps<{
    /** Meaning of the hint: neutral information, a success, a caution or an error. */
    tone?: 'info' | 'success' | 'warning' | 'error'
  }>(),
  { tone: 'info' },
)
</script>

<template>
  <div class="info-hint" :class="`info-hint--${tone}`" :role="tone === 'error' ? 'alert' : 'note'">
    <svg
      class="info-hint__icon"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9" stroke-width="2" />
      <path v-if="tone === 'success'" d="m8 12.5 2.8 2.8L16 9.5" stroke-width="2" />
      <path v-else-if="tone === 'info'" d="M12 11v5M12 8v.01" stroke-width="2.5" />
      <path v-else d="M12 7.5v5.5M12 16v.01" stroke-width="2.5" />
    </svg>
    <p class="info-hint__text"><slot /></p>
  </div>
</template>

<style scoped>
.info-hint {
  display: flex;
  align-items: flex-start;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border-inline-start: var(--focus-ring-width) solid var(--hint-color);
  border-radius: var(--radius-md);
  background: var(--hint-soft);
  color: var(--color-text);
  font-size: var(--font-size-sm);
}

.info-hint--info {
  --hint-color: var(--color-info);
  --hint-soft: var(--color-info-soft);
}

.info-hint--success {
  --hint-color: var(--color-success);
  --hint-soft: var(--color-success-soft);
}

.info-hint--warning {
  --hint-color: var(--color-warning);
  --hint-soft: var(--color-warning-soft);
}

.info-hint--error {
  --hint-color: var(--color-danger);
  --hint-soft: var(--color-danger-soft);
}

.info-hint__icon {
  flex: none;
  width: var(--size-icon);
  height: var(--size-icon);
  color: var(--hint-color);
}
</style>
