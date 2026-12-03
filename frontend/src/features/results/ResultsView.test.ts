import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import * as client from '@/core/api/jobClient'
import { createAppI18n } from '@/i18n'
import { createAppRouter } from '@/router'
import ResultsView from './ResultsView.vue'
import { useJobStore } from './jobStore'

/** A running job: clip 1 done, clip 2 being made, clip 3 failed. */
const job: client.JobData = {
  id: 'j1',
  title: 'My Talk',
  status: 'running',
  step: 'creating',
  error: null,
  downloadMode: 'sections',
  keepDownloads: false,
  outputDir: 'C:\\Users\\me\\Videos\\OwnClipping',
  progress: {
    jobId: 'j1',
    status: 'running',
    step: 'creating',
    clipIndex: 2,
    clipCount: 3,
    percent: 45,
    stepFraction: 0.3,
  },
  clips: [
    {
      position: 1,
      start: 0,
      end: 30,
      status: 'done',
      step: null,
      progress: 1,
      outputPath: 'a',
      error: null,
    },
    {
      position: 2,
      start: 30,
      end: 60,
      status: 'running',
      step: 'creating',
      progress: 0.3,
      outputPath: null,
      error: null,
    },
    {
      position: 3,
      start: 60,
      end: 90,
      status: 'failed',
      step: null,
      progress: 0,
      outputPath: null,
      error: 'no_internet',
    },
  ],
}

/** Mounts the screen; `current` is the job already in the store, or none. */
async function mountView(current: client.JobData | null, latest: client.JobData | null = null) {
  const pinia = createPinia()
  setActivePinia(pinia)
  vi.spyOn(client, 'fetchLatestJob').mockResolvedValue(latest)
  vi.spyOn(client, 'followJob').mockReturnValue(() => undefined)
  useJobStore().job = current
  const router = createAppRouter(createMemoryHistory())
  await router.push('/results')
  const wrapper = mount(ResultsView, { global: { plugins: [pinia, createAppI18n(), router] } })
  await flushPromises()
  return wrapper
}

describe('ResultsView', () => {
  afterEach(() => vi.restoreAllMocks())

  it('shows overall progress, the clip and step, and each clip with its own state', async () => {
    const wrapper = await mountView(job)
    expect(wrapper.text()).toContain('Making your clips')
    expect(wrapper.text()).toContain('Clip 2 of 3 · Creating the clip')
    expect(wrapper.find('[role="progressbar"]').attributes('aria-valuenow')).toBe('45')
    expect(wrapper.text()).toContain('C:\\Users\\me\\Videos\\OwnClipping')
    const rows = wrapper.findAll('.clip-list-item')
    expect(rows).toHaveLength(3)
    expect(rows[0].text()).toContain('Done')
    expect(rows[1].text()).toContain('Creating the clip')
    expect(rows[2].text()).toContain('No internet connection.')
  })

  it('cancels the running job', async () => {
    const wrapper = await mountView(job)
    const cancel = vi.spyOn(client, 'cancelJob').mockResolvedValue({ ...job, status: 'cancelled' })
    await wrapper.find('.progress-card .secondary-button').trigger('click')
    expect(cancel).toHaveBeenCalledWith('j1')
  })

  it('disables the primary button while the job runs and enables it afterwards', async () => {
    const running = await mountView(job)
    expect(running.find('.primary-button').attributes('disabled')).toBeDefined()
    const finished = await mountView({
      ...job,
      status: 'done',
      progress: { ...job.progress, status: 'done' },
    })
    expect(finished.find('.primary-button').attributes('disabled')).toBeUndefined()
    expect(finished.text()).toContain('Ready, but some clips failed')
  })

  it('reads the latest job after a reload', async () => {
    const wrapper = await mountView(null, job)
    expect(wrapper.text()).toContain('My Talk')
  })

  it('explains when there is no job yet', async () => {
    const wrapper = await mountView(null, null)
    expect(wrapper.text()).toContain('No clips yet')
  })
})
