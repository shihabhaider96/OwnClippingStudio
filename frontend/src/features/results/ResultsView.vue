<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { clipFileUrl, clipThumbnailUrl, type ClipStatus, type JobClip } from '@/core/api/jobClient'
import AppCard from '@/core/design-system/components/AppCard.vue'
import ClipCard from '@/core/design-system/components/ClipCard.vue'
import ClipListItem from '@/core/design-system/components/ClipListItem.vue'
import ConfirmDialog from '@/core/design-system/components/ConfirmDialog.vue'
import EmptyState from '@/core/design-system/components/EmptyState.vue'
import ErrorState from '@/core/design-system/components/ErrorState.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import LoadingState from '@/core/design-system/components/LoadingState.vue'
import ProgressCard from '@/core/design-system/components/ProgressCard.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import SuccessBanner from '@/core/design-system/components/SuccessBanner.vue'
import TextButton from '@/core/design-system/components/TextButton.vue'
import VideoPlayerDialog from '@/core/design-system/components/VideoPlayerDialog.vue'
import { formatBytes } from '@/core/utils/bytes'
import { formatTime } from '@/core/utils/time'
import StepScreen from '@/features/shell/StepScreen.vue'
import { STEP_PATHS } from '@/router/steps'
import { useJobStore } from './jobStore'

const { t, te } = useI18n()
const router = useRouter()
const store = useJobStore()

/** Clip number waiting for the delete confirmation, or `null`. */
const pendingDelete = ref<number | null>(null)
/** Clip number playing in the modal player, or `null`. */
const playing = ref<number | null>(null)
const confirmingCancel = ref(false)

onMounted(() => {
  // A job that was just started is already in the store; after a reload read the latest one.
  if (store.job) void store.loadStorage()
  else void store.loadLatest()
})
onUnmounted(() => store.unfollow())

const job = computed(() => store.job)
const readyCount = computed(() => store.readyClips.length)
const failedCount = computed(() => store.failedClips.length)
/** Clips shown in the grid: finished ones and failed ones (deleted ones are gone). */
const gridClips = computed(
  () => job.value?.clips.filter((clip) => clip.status === 'done' || clip.status === 'failed') ?? [],
)
const playingClip = computed(() => job.value?.clips.find((c) => c.position === playing.value))

/** Friendly text for an error code, falling back to a general message. */
function errorText(code: string | null): string {
  if (!code) return ''
  return te(`results.clipErrors.${code}`)
    ? t(`results.clipErrors.${code}`)
    : t('results.clipErrors.unknown')
}

/** Title of the progress card: what is happening right now. */
const progressTitle = computed(() => {
  const progress = job.value?.progress
  if (!progress?.step) return t('results.progress.preparing')
  const counts = { current: progress.clipIndex ?? 1, total: progress.clipCount }
  if (progress.step === 'finding_speaker') return t('results.progress.finding')
  if (progress.step === 'downloading') {
    return progress.clipIndex === null
      ? t('results.progress.downloadingVideo')
      : t('results.progress.downloading', counts)
  }
  return t('results.progress.creating', counts)
})

/** Maps the engine's clip state to the list item's state. */
function listStatus(status: ClipStatus): 'queued' | 'processing' | 'done' | 'failed' {
  if (status === 'running') return 'processing'
  if (status === 'cancelled' || status === 'deleted') return 'failed'
  return status
}

/** Status text of one row while processing. */
function rowStatusText(clip: JobClip): string {
  if (clip.status === 'failed') return errorText(clip.error)
  if (clip.status === 'running' && clip.step) return t(`results.step.${clip.step}`)
  return t(`results.rowStatus.${clip.status}`)
}

/** "0:00:30 – 0:01:00 · 12.4 MB" for the card. */
function detailOf(clip: JobClip): string {
  const range = `${formatTime(clip.start)} – ${formatTime(clip.end)}`
  return clip.sizeBytes === null ? range : `${range} · ${formatBytes(clip.sizeBytes)}`
}

/** Look of a card: failed, finished but file gone, or ready. */
function cardState(clip: JobClip): 'ready' | 'failed' | 'missing' {
  if (clip.status === 'failed') return 'failed'
  return clip.fileMissing ? 'missing' : 'ready'
}

/** Status text under a card that is not ready. */
function cardStatus(clip: JobClip): string {
  return clip.status === 'failed' ? errorText(clip.error) : t('results.card.missing')
}

/** Saves a clip with the browser's download (the backend answers as an attachment). */
function download(clip: JobClip): void {
  if (!job.value) return
  const link = document.createElement('a')
  link.href = clipFileUrl(job.value.id, clip.position, true)
  link.download = ''
  link.click()
}

/** Deletes the clip the person confirmed. */
async function confirmDelete(): Promise<void> {
  const position = pendingDelete.value
  pendingDelete.value = null
  if (position !== null) await store.removeClip(position)
}

/** Stops the job after the person confirmed. */
async function confirmCancel(): Promise<void> {
  confirmingCancel.value = false
  await store.cancel()
}

/** The one primary button: shows the folder with the clips. */
function openFolder(): Promise<boolean> {
  return store.showFolder()
}

/** Goes back to the clip settings; the same video stays chosen. */
function makeMore(): void {
  void router.push(STEP_PATHS.clips)
}
</script>

<template>
  <StepScreen
    :primary-label="t('results.primary.openFolder')"
    :primary-disabled="!job || store.isActive"
    :before-next="openFolder"
    stay
  >
    <template v-if="job && !store.isActive" #secondary>
      <SecondaryButton @click="makeMore">{{ t('results.makeMore') }}</SecondaryButton>
    </template>
    <template #settings>
      <LoadingState v-if="store.loading" :label="t('results.progress.preparing')" />
      <EmptyState
        v-else-if="!job"
        :title="t('results.empty.title')"
        :description="t('results.empty.description')"
      />
      <template v-else-if="store.isActive">
        <AppCard>
          <SectionHeader :title="job.title" :description="t('results.description')" />
          <ProgressCard
            :title="progressTitle"
            :status-label="
              t('results.progress.percent', { percent: Math.round(job.progress.percent) })
            "
            :percent="job.progress.percent"
          >
            <SecondaryButton @click="confirmingCancel = true">
              {{ t('results.cancel.button') }}
            </SecondaryButton>
          </ProgressCard>
          <InfoHint>{{ t('results.progress.hint') }}</InfoHint>
          <InfoHint v-if="store.loadFailed" tone="warning">{{ t('results.loadFailed') }}</InfoHint>
        </AppCard>
        <AppCard>
          <ClipListItem
            v-for="clip in job.clips"
            :key="clip.position"
            :title="t('results.clip', { number: clip.position })"
            :range-label="`${formatTime(clip.start)} – ${formatTime(clip.end)}`"
            :status="listStatus(clip.status)"
            :status-label="rowStatusText(clip)"
            :duration-seconds="clip.end - clip.start"
          />
        </AppCard>
      </template>
      <template v-else>
        <AppCard>
          <SectionHeader :title="job.title" />
          <InfoHint v-if="job.status === 'cancelled' && readyCount > 0">
            {{ t('results.stopped.message') }}
          </InfoHint>
          <SuccessBanner
            v-if="readyCount > 0 && failedCount === 0"
            :title="t('results.ready', { count: readyCount }, readyCount)"
            :message="t('results.saved', { folder: job.outputDir })"
          />
          <SuccessBanner
            v-else-if="readyCount > 0"
            :title="
              t('results.partial.title', { ready: readyCount, total: readyCount + failedCount })
            "
            :message="t('results.partial.message', { count: failedCount }, failedCount)"
          />
          <ErrorState
            v-else-if="job.status === 'failed'"
            :title="t('results.failedAll.title')"
            :description="errorText(job.error)"
          />
          <EmptyState
            v-else-if="job.status === 'cancelled'"
            :title="t('results.stopped.title')"
            :description="t('results.stopped.message')"
          />
          <EmptyState
            v-else
            :title="t('results.allDeleted.title')"
            :description="t('results.allDeleted.message')"
          />
          <SecondaryButton v-if="failedCount > 0" @click="store.retry()">
            {{ t('results.retryAll') }}
          </SecondaryButton>
          <InfoHint v-if="store.actionError" tone="error">
            {{ t('results.actionErrors.title') }}
            {{ t(`results.actionErrors.${store.actionError}`) }}
          </InfoHint>
          <InfoHint v-if="store.loadFailed" tone="warning">{{ t('results.loadFailed') }}</InfoHint>
        </AppCard>
        <ul v-if="gridClips.length > 0" class="results__grid">
          <li v-for="clip in gridClips" :key="clip.position">
            <ClipCard
              :title="t('results.clip', { number: clip.position })"
              :detail="detailOf(clip)"
              :duration-seconds="clip.end - clip.start"
              :state="cardState(clip)"
              :status-label="cardStatus(clip)"
              :thumbnail-src="
                clip.status === 'done' ? clipThumbnailUrl(job.id, clip.position) : null
              "
              :play-label="t('results.card.play', { number: clip.position })"
              @play="playing = clip.position"
            >
              <template v-if="cardState(clip) === 'ready'">
                <TextButton @click="download(clip)">{{ t('results.card.download') }}</TextButton>
                <TextButton @click="store.showFolder(clip.position)">
                  {{ t('results.card.openFolder') }}
                </TextButton>
                <TextButton danger @click="pendingDelete = clip.position">
                  {{ t('results.card.delete') }}
                </TextButton>
              </template>
              <SecondaryButton
                v-else-if="cardState(clip) === 'failed'"
                @click="store.retry(clip.position)"
              >
                {{ t('results.card.retry') }}
              </SecondaryButton>
            </ClipCard>
          </li>
        </ul>
        <p v-if="store.storage" class="results__storage">
          {{
            t('results.storage', {
              free: formatBytes(store.storage.freeBytes),
              used: formatBytes(store.storage.todayBytes),
            })
          }}
        </p>
      </template>
    </template>
  </StepScreen>
  <ConfirmDialog
    :open="confirmingCancel"
    :title="t('results.cancel.title')"
    :message="t('results.cancel.message')"
    :confirm-label="t('results.cancel.confirm')"
    :cancel-label="t('results.cancel.keepGoing')"
    danger
    @confirm="confirmCancel"
    @cancel="confirmingCancel = false"
  />
  <ConfirmDialog
    :open="pendingDelete !== null"
    :title="t('results.deleteDialog.title')"
    :message="t('results.deleteDialog.message')"
    :confirm-label="t('results.deleteDialog.confirm')"
    :cancel-label="t('results.deleteDialog.cancel')"
    danger
    @confirm="confirmDelete"
    @cancel="pendingDelete = null"
  />
  <VideoPlayerDialog
    :open="playing !== null"
    :title="playingClip ? t('results.clip', { number: playingClip.position }) : ''"
    :src="job && playingClip ? clipFileUrl(job.id, playingClip.position) : null"
    :close-label="t('results.player.close')"
    @close="playing = null"
  />
</template>

<style scoped>
.results__grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(10.5rem, 1fr));
  gap: var(--space-3);
  padding: 0;
  list-style: none;
}

.results__storage {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
