<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ClipStatus } from '@/core/api/jobClient'
import AppCard from '@/core/design-system/components/AppCard.vue'
import ClipListItem from '@/core/design-system/components/ClipListItem.vue'
import EmptyState from '@/core/design-system/components/EmptyState.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import LoadingState from '@/core/design-system/components/LoadingState.vue'
import ProgressCard from '@/core/design-system/components/ProgressCard.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import { formatClipTime } from '@/core/utils/time'
import StepScreen from '@/features/shell/StepScreen.vue'
import { useJobStore } from './jobStore'

const { t, te } = useI18n()
const store = useJobStore()

onMounted(() => {
  // A job that was just started is already in the store; after a reload read the latest one.
  if (!store.job) void store.loadLatest()
})
onUnmounted(() => store.unfollow())

/** Maps the engine's clip state to the list item's three-colour state. */
function listStatus(status: ClipStatus): 'queued' | 'processing' | 'done' | 'failed' {
  if (status === 'running') return 'processing'
  if (status === 'cancelled') return 'failed'
  return status
}

/** Overall bar state. */
const barStatus = computed(() => {
  const job = store.job
  if (!job) return 'running' as const
  if (job.status === 'done') return job.clips.some((c) => c.status === 'failed') ? 'error' : 'done'
  return job.status === 'failed' || job.status === 'cancelled' ? ('error' as const) : 'running'
})

/** Title of the overall bar. */
const overallTitle = computed(() => {
  const job = store.job
  if (!job) return ''
  if (job.status === 'done') {
    return t(
      job.clips.some((c) => c.status === 'failed')
        ? 'results.overall.doneWithErrors'
        : 'results.overall.done',
    )
  }
  return t(`results.overall.${job.status}`)
})

/** Second line of the overall bar: which clip and what is happening to it. */
const overallStatus = computed(() => {
  const job = store.job
  if (!job) return ''
  const { clipIndex, clipCount, step } = job.progress
  if (job.status === 'running' && clipIndex !== null && step) {
    return `${t('results.clipOf', { current: clipIndex, count: clipCount })} · ${t(`results.step.${step}`)}`
  }
  return t('results.finished', { done: store.finishedCount, count: job.clips.length })
})

/** Friendly text for a clip's error code, falling back to a general message. */
function errorText(code: string | null): string {
  if (!code) return ''
  return te(`results.clipErrors.${code}`)
    ? t(`results.clipErrors.${code}`)
    : t('results.clipErrors.unknown')
}

/** Status text of one clip row. */
function clipStatusText(status: ClipStatus, step: string | null, error: string | null): string {
  if (status === 'failed') return errorText(error)
  if (status === 'running' && step) return t(`results.step.${step}`)
  return t(`results.status.${status}`)
}
</script>

<template>
  <StepScreen :primary-disabled="store.isActive">
    <template #settings>
      <LoadingState v-if="store.loading" :label="t('results.overall.queued')" />
      <EmptyState
        v-else-if="!store.job"
        :title="t('results.empty.title')"
        :description="t('results.empty.description')"
      />
      <template v-else>
        <AppCard>
          <SectionHeader :title="store.job.title" :description="t('results.description')" />
          <ProgressCard
            :title="overallTitle"
            :status-label="overallStatus"
            :percent="store.job.progress.percent"
            :status="barStatus"
          >
            <SecondaryButton v-if="store.isActive" @click="store.cancel()">
              {{ t('results.cancel') }}
            </SecondaryButton>
          </ProgressCard>
          <InfoHint v-if="store.loadFailed" tone="warning">{{ t('results.loadFailed') }}</InfoHint>
          <InfoHint v-if="store.job.error" tone="error">{{ errorText(store.job.error) }}</InfoHint>
          <p class="results__folder">{{ t('results.saved', { folder: store.job.outputDir }) }}</p>
        </AppCard>
        <AppCard>
          <ClipListItem
            v-for="clip in store.job.clips"
            :key="clip.position"
            :title="t('results.clip', { number: clip.position })"
            :range-label="`${formatClipTime(clip.start, 3600)} – ${formatClipTime(clip.end, 3600)}`"
            :status="listStatus(clip.status)"
            :status-label="clipStatusText(clip.status, clip.step, clip.error)"
            :duration-seconds="clip.end - clip.start"
          />
        </AppCard>
      </template>
    </template>
  </StepScreen>
</template>

<style scoped>
.results__folder {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
  overflow-wrap: anywhere;
}
</style>
