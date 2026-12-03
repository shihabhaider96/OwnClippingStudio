<script setup lang="ts">
import { onMounted } from 'vue'
import type { JobClip, JobData, JobStatus } from '@/core/api/jobClient'
import { useJobStore } from './jobStore'
import ResultsView from './ResultsView.vue'

/** Builds a job for a story. */
function makeJob(
  status: JobStatus,
  clips: JobClip[],
  percent: number,
  error: string | null = null,
): JobData {
  return {
    id: 'story',
    title: 'My long talk',
    status,
    step: status === 'running' ? 'creating' : null,
    error,
    downloadMode: 'sections',
    keepDownloads: false,
    outputDir: 'C:\\Users\\me\\Videos\\OwnClipping',
    progress: {
      jobId: 'story',
      status,
      step: status === 'running' ? 'creating' : null,
      clipIndex: status === 'running' ? 2 : null,
      clipCount: clips.length,
      percent,
      stepFraction: 0.3,
    },
    clips,
  }
}

/** One clip row. */
function clip(position: number, status: JobClip['status'], error: string | null = null): JobClip {
  return {
    position,
    start: (position - 1) * 30,
    end: position * 30,
    status,
    step: status === 'running' ? 'creating' : null,
    progress: status === 'done' ? 1 : 0,
    outputPath: null,
    error,
  }
}

const store = useJobStore()
const variants: Record<string, JobData | null> = {
  Empty: null,
  Running: makeJob('running', [clip(1, 'done'), clip(2, 'running'), clip(3, 'queued')], 45),
  Done: makeJob('done', [clip(1, 'done'), clip(2, 'done'), clip(3, 'done')], 100),
  'Some failed': makeJob('done', [clip(1, 'done'), clip(2, 'failed', 'no_internet')], 100),
  Failed: makeJob('failed', [clip(1, 'failed', 'ffmpeg_failed')], 100, 'all_clips_failed'),
}

/** Shows one variant: the store is shared, so each variant sets its job when it is shown. */
function show(name: string): void {
  store.job = variants[name]
}

onMounted(() => show('Running'))
</script>

<template>
  <Story title="Features/ResultsView">
    <Variant v-for="name in Object.keys(variants)" :key="name" :title="name">
      <template #default>
        <button type="button" @click="show(name)">{{ name }}</button>
        <ResultsView />
      </template>
    </Variant>
  </Story>
</template>
