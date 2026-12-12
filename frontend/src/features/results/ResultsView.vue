<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { clipFileUrl, clipThumbnailUrl, type ClipStatus, type JobClip } from '@/core/api/jobClient'
import { thumbnailUrl } from '@/core/api/thumbnailClient'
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
import { focusMainContent } from '@/core/utils/focus'
import { useOnTabVisible } from '@/core/utils/tabVisibility'
import { formatDateTime, formatTime } from '@/core/utils/time'
import StepScreen from '@/features/shell/StepScreen.vue'
import ThumbnailDialog from '@/features/thumbnails/components/ThumbnailDialog.vue'
import { useThumbnailStore } from '@/features/thumbnails/thumbnailStore'
import { STEP_PATHS } from '@/router/steps'
import JobHistoryList from './components/JobHistoryList.vue'
import { useJobStore } from './jobStore'

const { t, te, locale } = useI18n()
const router = useRouter()
const store = useJobStore()
const thumbnails = useThumbnailStore()
/** Clip number whose thumbnail is being edited, or `null`. */
const editing = ref<number | null>(null)

/** Clip number waiting for the delete confirmation, or `null`. */
const pendingDelete = ref<number | null>(null)
/** Clip number playing in the modal player, or `null`. */
const playing = ref<number | null>(null)
const confirmingCancel = ref(false)

onMounted(() => {
  // A job that was just started is already in the store; after a reload read the latest one.
  if (store.job) void Promise.all([store.loadStorage(), store.loadHistory()])
  else void store.loadLatest()
})
onUnmounted(() => {
  store.unfollow()
  thumbnails.unfollow()
})
useOnTabVisible(() => void store.sync())

const job = computed(() => store.job)
const readyCount = computed(() => store.readyClips.length)
const failedCount = computed(() => store.failedClips.length)
/** Clips shown in the grid: finished ones and failed ones (deleted ones are gone). */
const gridClips = computed(
  () => job.value?.clips.filter((clip) => clip.status === 'done' || clip.status === 'failed') ?? [],
)
// A finished, deleted or retried clip changes which thumbnails there are.
watch(
  () => `${store.job?.id ?? ''}:${store.readyClips.map((clip) => clip.position).join(',')}`,
  () => {
    if (store.job && store.readyClips.length > 0) void thumbnails.load(store.job.id)
  },
  { immediate: true },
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

/** "0:00:30 – 0:01:00". */
function rangeOf(clip: JobClip): string {
  return t('results.range', { start: formatTime(clip.start), end: formatTime(clip.end) })
}

/** The range and, once there is a file, its size; a thumbnail still to come is named too. */
function detailOf(clip: JobClip): string {
  if (clip.sizeBytes === null) return rangeOf(clip)
  const detail = t('results.rangeSize', {
    range: rangeOf(clip),
    size: formatBytes(clip.sizeBytes),
  })
  const status = thumbnails.itemOf(clip.position)?.status
  if (status !== 'waiting' && status !== 'making' && status !== 'failed') return detail
  return `${detail} · ${t(`thumbnails.${status}`)}`
}

/** Whether a clip has a finished thumbnail. */
function hasThumbnail(clip: JobClip): boolean {
  return thumbnails.itemOf(clip.position)?.status === 'ready'
}

/** Saves a clip's thumbnail with the browser's download. */
function downloadThumbnail(position: number): void {
  const item = thumbnails.itemOf(position)
  if (!job.value || !item) return
  saveAs(thumbnailUrl(job.value.id, position, item.version, true))
}

/** The jobs of the history in words. */
const historyItems = computed(() =>
  store.history.map((item) => {
    const date = formatDateTime(item.createdAt, locale.value)
    const total = item.clips.length
    const done = item.clips.filter((clip) => clip.status === 'done').length
    return {
      id: item.id,
      title: item.title,
      detail: t('results.history.detail', { date, done, total }, total),
      openLabel: t('results.history.openLabel', { title: item.title, date }),
    }
  }),
)

/** Look of a card: failed, finished but file gone, or ready. */
function cardState(clip: JobClip): 'ready' | 'failed' | 'missing' {
  if (clip.status === 'failed') return 'failed'
  return clip.fileMissing ? 'missing' : 'ready'
}

/** Status text under a card that is not ready. */
function cardStatus(clip: JobClip): string {
  return clip.status === 'failed' ? errorText(clip.error) : t('results.card.missing')
}

/** Starts a browser download; the backend answers with the file as an attachment. */
function saveAs(url: string): void {
  const link = document.createElement('a')
  link.href = url
  link.download = ''
  link.click()
}

/** Saves a clip. */
function download(clip: JobClip): void {
  if (job.value) saveAs(clipFileUrl(job.value.id, clip.position, true))
}

/** Deletes the clip the person confirmed. */
async function confirmDelete(): Promise<void> {
  const position = pendingDelete.value
  pendingDelete.value = null
  if (position !== null) await keepFocus(() => store.removeClip(position))
}

/** Runs an action that removes the pressed button, then gives keyboard focus a place again. */
async function keepFocus(action: () => Promise<unknown>): Promise<void> {
  await action()
  await nextTick()
  focusMainContent()
}

/** Stops the job after the person confirmed. */
async function confirmCancel(): Promise<void> {
  confirmingCancel.value = false
  await keepFocus(() => store.cancel())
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
            :range-label="rangeOf(clip)"
            :status="listStatus(clip.status)"
            :status-label="rowStatusText(clip)"
            :duration-seconds="clip.lengthSeconds"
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
          <SecondaryButton v-if="failedCount > 0" @click="keepFocus(() => store.retry())">
            {{ t('results.retryAll') }}
          </SecondaryButton>
          <InfoHint v-if="store.actionError" tone="error">
            {{ t('results.actionErrors.title') }}
            {{ t(`results.actionErrors.${store.actionError}`) }}
          </InfoHint>
          <InfoHint v-if="store.loadFailed" tone="warning">{{ t('results.loadFailed') }}</InfoHint>
        </AppCard>
        <AppCard v-if="readyCount > 0">
          <SecondaryButton
            :disabled="thumbnails.busy || thumbnails.missingCount === 0"
            @click="thumbnails.make()"
          >
            {{ t('thumbnails.makeAll') }}
          </SecondaryButton>
          <InfoHint
            v-if="thumbnails.items.length > 0 && !thumbnails.busy && thumbnails.missingCount === 0"
          >
            {{ t('thumbnails.allMade') }}
          </InfoHint>
          <InfoHint>{{ t('thumbnails.uploadHelp') }}</InfoHint>
          <InfoHint v-if="thumbnails.error && editing === null" tone="error">
            {{ t(`thumbnails.errors.${thumbnails.error}`) }}
          </InfoHint>
        </AppCard>
        <ul v-if="gridClips.length > 0" class="results__grid">
          <li v-for="clip in gridClips" :key="clip.position">
            <ClipCard
              :title="t('results.clip', { number: clip.position })"
              :detail="detailOf(clip)"
              :duration-seconds="clip.lengthSeconds"
              :state="cardState(clip)"
              :status-label="cardStatus(clip)"
              :thumbnail-src="
                clip.status === 'done' ? clipThumbnailUrl(job.id, clip.position) : null
              "
              :play-label="t('results.card.play', { number: clip.position })"
              @play="playing = clip.position"
            >
              <template v-if="cardState(clip) === 'ready'">
                <TextButton
                  :aria-label="t('results.card.downloadLabel', { number: clip.position })"
                  @click="download(clip)"
                >
                  {{ t('results.card.download') }}
                </TextButton>
                <TextButton
                  v-if="thumbnails.itemOf(clip.position)"
                  :aria-label="t('thumbnails.editLabel', { number: clip.position })"
                  @click="editing = clip.position"
                >
                  {{ t('thumbnails.edit') }}
                </TextButton>
                <TextButton
                  v-if="hasThumbnail(clip)"
                  :aria-label="t('thumbnails.downloadLabel', { number: clip.position })"
                  @click="downloadThumbnail(clip.position)"
                >
                  {{ t('thumbnails.download') }}
                </TextButton>
                <TextButton
                  :aria-label="t('results.card.openFolderLabel', { number: clip.position })"
                  @click="store.showFolder(clip.position)"
                >
                  {{ t('results.card.openFolder') }}
                </TextButton>
                <TextButton
                  danger
                  :aria-label="t('results.card.deleteLabel', { number: clip.position })"
                  @click="pendingDelete = clip.position"
                >
                  {{ t('results.card.delete') }}
                </TextButton>
              </template>
              <SecondaryButton
                v-else-if="cardState(clip) === 'failed'"
                :aria-label="t('results.card.retryLabel', { number: clip.position })"
                @click="keepFocus(() => store.retry(clip.position))"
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
      <AppCard v-if="!store.loading && historyItems.length > 1">
        <SectionHeader
          :title="t('results.history.title')"
          :description="t('results.history.description')"
        />
        <JobHistoryList
          :items="historyItems"
          :current-id="job?.id ?? null"
          :open-text="t('results.history.open')"
          :shown-text="t('results.history.shown')"
          @open="keepFocus(() => store.openJob($event))"
        />
      </AppCard>
    </template>
  </StepScreen>
  <ThumbnailDialog
    :job-id="job?.id ?? null"
    :position="editing"
    @close="editing = null"
    @download="downloadThumbnail"
    @open-folder="store.showFolder($event)"
  />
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
  grid-template-columns: repeat(auto-fill, minmax(var(--size-clip-card-min), 1fr));
  gap: var(--space-3);
  padding: 0;
  list-style: none;
}

.results__storage {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
