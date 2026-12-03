<script setup lang="ts">
import { useJobStore } from './jobStore'
import ResultsScenario from './story/ResultsScenario.vue'
import ResultsView from './ResultsView.vue'
import { makeClip, makeJob, storage } from './resultsFixtures'

const store = useJobStore()
store.storage = storage

const scenarios = {
  Loading: () => {
    store.job = null
    store.loading = true
  },
  Empty: () => {
    store.job = null
    store.loading = false
  },
  Processing: () => {
    store.loading = false
    store.job = makeJob(
      'running',
      [makeClip(1, 'done'), makeClip(2, 'running'), makeClip(3, 'queued'), makeClip(4, 'queued')],
      38,
    )
  },
  Done: () => {
    store.loading = false
    store.job = makeJob(
      'done',
      [1, 2, 3, 4].map((n) => makeClip(n, 'done')),
      100,
    )
  },
  'Some failed': () => {
    store.loading = false
    store.job = makeJob(
      'done',
      [makeClip(1, 'done'), makeClip(2, 'failed'), makeClip(3, 'done')],
      100,
    )
  },
  'File missing': () => {
    store.loading = false
    store.job = makeJob('done', [makeClip(1, 'done', { fileMissing: true, sizeBytes: null })], 100)
  },
  'All failed': () => {
    store.loading = false
    store.job = makeJob('failed', [makeClip(1, 'failed')], 100, 'all_clips_failed')
  },
  Stopped: () => {
    store.loading = false
    store.job = makeJob('cancelled', [makeClip(1, 'done'), makeClip(2, 'cancelled')], 50)
  },
} as const
</script>

<template>
  <Story title="Features/ResultsView">
    <Variant v-for="(show, name) in scenarios" :key="name" :title="name">
      <template #default>
        <ResultsScenario :apply="show" />
        <ResultsView />
      </template>
    </Variant>
  </Story>
</template>
