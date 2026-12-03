<script setup lang="ts">
withDefaults(
  defineProps<{
    /** Heading text. */
    title: string
    /** One helper line under the heading. */
    description?: string
    /** Heading level, so screens keep a correct outline (h2 for sections, h3 inside cards). */
    level?: 2 | 3
  }>(),
  { description: undefined, level: 2 },
)
</script>

<template>
  <header class="section-header">
    <div class="section-header__text">
      <component :is="`h${level}`" class="section-header__title">{{ title }}</component>
      <p v-if="description" class="section-header__description">{{ description }}</p>
    </div>
    <div v-if="$slots.default" class="section-header__actions"><slot /></div>
  </header>
</template>

<style scoped>
.section-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-4);
}

.section-header__title {
  margin: 0;
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  line-height: var(--line-height-tight);
}

.section-header__description {
  margin-top: var(--space-1);
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.section-header__actions {
  display: flex;
  gap: var(--space-2);
}
</style>
