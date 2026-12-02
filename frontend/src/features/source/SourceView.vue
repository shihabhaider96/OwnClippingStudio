<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import EmptyState from '@/core/design-system/components/EmptyState.vue'

const { t } = useI18n()
</script>

<template>
  <EmptyState :title="t('source.title')" :description="t('source.description')">
    <p class="source-view__note">{{ t('source.permissionNote') }}</p>
  </EmptyState>
</template>

<style scoped>
.source-view__note {
  font-size: var(--font-size-sm);
  color: var(--color-text-muted);
}
</style>
