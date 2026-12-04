<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { GpuPartData, GraphicsData } from '@/core/api/storageClient'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import LoadingState from '@/core/design-system/components/LoadingState.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import SwitchField from '@/core/design-system/components/SwitchField.vue'
import { formatBytes } from '@/core/utils/bytes'
import type { StorageErrorCode } from '../storageStore'

const props = defineProps<{
  /** The card and what can use it, or `null` while it is read. */
  graphics: GraphicsData | null
  /** Why reading or saving failed. */
  error?: StorageErrorCode | null
}>()

const emit = defineEmits<{
  /** The "Use graphics card" switch changed. */
  (e: 'use-gpu', value: boolean): void
}>()

const { t } = useI18n()

/** One line per part of the app that could run on the card. */
const parts = computed(() =>
  props.graphics
    ? (['export', 'captions'] as const).map((name) => ({ name, text: line(props.graphics![name]) }))
    : [],
)

/** Where a part runs, and why when it is not the card. */
function line(part: GpuPartData): string {
  if (part.reason === 'checking') return t('settings.checking')
  if (part.reason) return t(`settings.graphics.reasons.${part.reason}`)
  return t(props.graphics?.enabled ? 'settings.graphics.onGpu' : 'settings.graphics.switchedOff')
}
</script>

<template>
  <section class="graphics">
    <SectionHeader
      :level="3"
      :title="t('settings.graphics.title')"
      :description="t('settings.graphics.description')"
    />
    <LoadingState v-if="!graphics && !error" :label="t('settings.checking')" />
    <template v-if="graphics">
      <SwitchField
        :model-value="graphics.enabled"
        :label="t('settings.graphics.use')"
        :hint="t('settings.graphics.hint')"
        @update:model-value="emit('use-gpu', $event)"
      />
      <p v-if="graphics.gpu">
        {{
          t('settings.graphics.card', {
            name: graphics.gpu.name,
            free: formatBytes(graphics.gpu.freeBytes),
            total: formatBytes(graphics.gpu.totalBytes),
          })
        }}
      </p>
      <p v-else>{{ t('settings.graphics.noCard') }}</p>
      <dl class="graphics__parts">
        <template v-for="part in parts" :key="part.name">
          <dt>{{ t(`settings.graphics.parts.${part.name}`) }}</dt>
          <dd>{{ part.text }}</dd>
        </template>
      </dl>
    </template>
    <InfoHint v-if="error" tone="error">{{ t(`settings.folders.errors.${error}`) }}</InfoHint>
  </section>
</template>

<style scoped>
.graphics {
  display: grid;
  gap: var(--space-3);
}

.graphics__parts {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: var(--space-1) var(--space-4);
  margin: 0;
  font-size: var(--font-size-sm);
}

.graphics__parts dt {
  font-weight: var(--font-weight-semibold);
}

.graphics__parts dd {
  margin: 0;
  color: var(--color-text-muted);
}
</style>
