<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AppCard from '@/core/design-system/components/AppCard.vue'
import EmptyState from '@/core/design-system/components/EmptyState.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import StepScreen from '@/features/shell/StepScreen.vue'

const { t } = useI18n()
</script>

<template>
  <StepScreen>
    <template #settings>
      <AppCard>
        <SectionHeader :title="t('style.title')" :description="t('style.description')" />
      </AppCard>
    </template>
    <template #preview>
      <EmptyState :title="t('preview.title')" :description="t('preview.description')" />
    </template>
  </StepScreen>
</template>
