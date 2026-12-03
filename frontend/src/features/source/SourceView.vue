<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AppCard from '@/core/design-system/components/AppCard.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import LoadingState from '@/core/design-system/components/LoadingState.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import StepScreen from '@/features/shell/StepScreen.vue'
import LinkInput from './components/LinkInput.vue'
import SourceCard from './components/SourceCard.vue'
import SourceErrorState from './components/SourceErrorState.vue'
import SourcePreview from './components/SourcePreview.vue'
import { useSourceStore } from './sourceStore'

const { t } = useI18n()
const store = useSourceStore()
</script>

<template>
  <StepScreen :primary-label="t('source.next')" :primary-disabled="!store.canContinue">
    <template #settings>
      <AppCard>
        <SectionHeader :title="t('source.title')" :description="t('source.description')" />
        <LinkInput
          v-model="store.linkDraft"
          :disabled="store.isBusy"
          @submit="store.submitLink($event)"
        />
        <div class="source-view__file">
          <span class="source-view__or">{{ t('source.or') }}</span>
          <SecondaryButton :disabled="store.isBusy" @click="store.pickFile()">
            {{ t('source.useFile') }}
          </SecondaryButton>
        </div>
        <InfoHint>{{ t('source.permissionNote') }}</InfoHint>
      </AppCard>
      <LoadingState v-if="store.phase === 'reading'" :label="t('source.reading')" />
      <LoadingState v-else-if="store.phase === 'picking'" :label="t('source.picking')" />
      <SourceErrorState
        v-else-if="store.phase === 'error' && store.error"
        :code="store.error.code"
        :detail="store.error.detail"
        :updating="store.updatingYtDlp"
        @retry="store.submitLink(store.linkDraft)"
        @update="store.updateReader()"
      />
      <template v-else-if="store.source">
        <SourceCard :source="store.source" @change="store.clear()" />
        <InfoHint v-if="store.updatedVersion" tone="success">
          {{ t('source.updatedYtDlp', { version: store.updatedVersion }) }}
        </InfoHint>
        <InfoHint v-if="store.streamRunning" tone="warning">
          {{ t('source.stillLive') }}
        </InfoHint>
      </template>
    </template>
    <template #preview>
      <SourcePreview :source="store.source" />
    </template>
  </StepScreen>
</template>

<style scoped>
.source-view__file {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.source-view__or {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
