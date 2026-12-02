<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import EmptyState from '@/core/design-system/components/EmptyState.vue'

const { t } = useI18n()
</script>

<template>
  <EmptyState :title="t('clipSettings.title')" :description="t('clipSettings.description')">
  </EmptyState>
</template>
