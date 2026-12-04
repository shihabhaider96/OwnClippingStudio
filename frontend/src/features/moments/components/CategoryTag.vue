<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { MomentCategory } from '@/core/api/momentClient'

defineProps<{
  /** Why the moment is worth watching. */
  category: MomentCategory
}>()

const { t } = useI18n()

/** One simple line drawing per category, on a 24 by 24 grid. */
const ICONS: Record<MomentCategory, string> = {
  funny: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM8 14c1 2 2.3 3 4 3s3-1 4-3M9 9v.5M15 9v.5',
  angry: 'M13 3 5 14h6l-1 7 9-12h-6l0-6Z',
  emotional: 'M12 20s-8-4.7-8-10.5A4.4 4.4 0 0 1 12 7a4.4 4.4 0 0 1 8 2.5C20 15.3 12 20 12 20Z',
  story: 'M12 6c-2-1.5-5-2-8-1.5v14c3-.5 6 0 8 1.5 2-1.5 5-2 8-1.5v-14c-3-.5-6 0-8 1.5Zm0 0v14',
  opinion: 'M4 5h16v11h-9l-5 4v-4H4V5Z',
  tip: 'M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.5.4.5 1 .5 1.6h6c0-.6 0-1.2.5-1.6A6 6 0 0 0 12 3Z',
  surprising: 'm12 3 2.4 6.1 6.6.4-5.1 4.2 1.7 6.4L12 16.5 6.4 20l1.7-6.4L3 9.5l6.6-.4L12 3Z',
}
</script>

<template>
  <span class="category-tag" :class="`category-tag--${category}`">
    <svg
      class="category-tag__icon"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
      aria-hidden="true"
    >
      <path :d="ICONS[category]" />
    </svg>
    {{ t(`moments.categories.${category}`) }}
  </span>
</template>

<style scoped>
.category-tag {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  padding: var(--space-1) var(--space-2);
  border: var(--border-width) solid currentColor;
  border-radius: var(--radius-pill);
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
}

.category-tag__icon {
  inline-size: var(--size-icon);
  block-size: var(--size-icon);
}

.category-tag--funny {
  color: var(--color-category-funny);
}

.category-tag--angry {
  color: var(--color-category-angry);
}

.category-tag--emotional {
  color: var(--color-category-emotional);
}

.category-tag--story {
  color: var(--color-category-story);
}

.category-tag--opinion {
  color: var(--color-category-opinion);
}

.category-tag--tip {
  color: var(--color-category-tip);
}

.category-tag--surprising {
  color: var(--color-category-surprising);
}
</style>
