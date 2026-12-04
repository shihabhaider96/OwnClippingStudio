<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { FolderKind, FoldersData } from '@/core/api/storageClient'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import LoadingState from '@/core/design-system/components/LoadingState.vue'
import ProgressCard from '@/core/design-system/components/ProgressCard.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import { formatBytes } from '@/core/utils/bytes'
import type { StorageErrorCode } from '../storageStore'

const props = defineProps<{
  /** Both folders and the move, or `null` while they are read. */
  folders: FoldersData | null
  /** The folder being chosen right now. */
  changing?: FolderKind | null
  /** Why reading or changing a folder failed. */
  error?: StorageErrorCode | null
}>()

const emit = defineEmits<{
  /** "Choose folder" of one of the two folders. */
  (e: 'choose', kind: FolderKind): void
}>()

const { t } = useI18n()

const moving = computed(() => props.folders?.move.status === 'moving')

/** The two folders in the order they are shown. */
const rows = computed(() =>
  props.folders
    ? (['clips', 'work'] as const).map((kind) => ({ kind, ...props.folders![kind] }))
    : [],
)
</script>

<template>
  <section class="folders">
    <SectionHeader
      :level="3"
      :title="t('settings.folders.title')"
      :description="t('settings.folders.description')"
    />
    <LoadingState v-if="!folders && !error" :label="t('settings.checking')" />
    <div v-for="row in rows" :key="row.kind" class="folders__row">
      <h4 class="folders__name">{{ t(`settings.folders.${row.kind}.title`) }}</h4>
      <p class="folders__muted">{{ t(`settings.folders.${row.kind}.hint`) }}</p>
      <p class="folders__path" dir="auto">{{ row.path }}</p>
      <p class="folders__muted">
        {{ t('settings.folders.free', { size: formatBytes(row.freeBytes) }) }}
      </p>
      <InfoHint v-if="row.note" tone="warning">
        {{ t(`settings.folders.notes.${row.note}`, { wanted: row.wanted }) }}
      </InfoHint>
      <SecondaryButton
        :disabled="moving || !!changing"
        :aria-label="t(`settings.folders.${row.kind}.choose`)"
        @click="emit('choose', row.kind)"
      >
        {{ t('settings.folders.choose') }}
      </SecondaryButton>
    </div>
    <InfoHint v-if="changing" tone="info">{{ t('settings.folders.dialog') }}</InfoHint>
    <ProgressCard
      v-if="folders && moving"
      :title="t('settings.folders.moving')"
      :status-label="t('settings.folders.percent', { percent: Math.round(folders.move.percent) })"
      :percent="folders.move.percent"
    />
    <InfoHint v-if="folders?.move.status === 'done'" tone="success">
      {{ t('settings.folders.moved') }}
    </InfoHint>
    <InfoHint v-if="error" tone="error">{{ t(`settings.folders.errors.${error}`) }}</InfoHint>
  </section>
</template>

<style scoped>
.folders,
.folders__row {
  display: grid;
  gap: var(--space-3);
}

.folders__row {
  justify-items: start;
  gap: var(--space-1);
}

.folders__name {
  margin: 0;
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
}

.folders__path {
  overflow-wrap: anywhere;
}

.folders__muted {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
