<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AppCard from '@/core/design-system/components/AppCard.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import StepScreen from '@/features/shell/StepScreen.vue'

const { t } = useI18n()
</script>

<template>
  <StepScreen>
    <template #settings>
      <AppCard>
        <SectionHeader :title="t('results.title')" :description="t('results.description')" />
      </AppCard>
    </template>
  </StepScreen>
</template>
