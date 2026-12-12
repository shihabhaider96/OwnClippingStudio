import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory } from 'vue-router'
import { describe, expect, it, vi } from 'vitest'
import App from './App.vue'
import * as client from './core/api/client'
import * as clipSettingsClient from './core/api/clipSettingsClient'
import * as jobClient from './core/api/jobClient'
import * as sourceClient from './core/api/sourceClient'
import * as styleClient from './core/api/styleClient'
import { createAppI18n } from './i18n'
import { createAppRouter } from './router'

/** A video the session already holds, so the first step can be completed. */
const video: sourceClient.SourceInfo = {
  id: 'a1',
  kind: 'link',
  title: 'Talk',
  channel: null,
  durationSeconds: 60,
  thumbnailUrl: null,
  liveStatus: 'not_live',
  isClippable: true,
  url: 'https://a.com/v',
  youtubeVideoId: null,
  extractor: null,
  availableHeights: [],
  width: 1920,
  height: 1080,
  isVertical: false,
  fileName: null,
  fileSizeBytes: null,
  folder: null,
  filePath: null,
}

/** What the backend answers when "Create" is pressed (already finished, so Start over is enabled). */
const finishedJob: jobClient.JobData = {
  id: 'j1',
  title: 'Talk',
  status: 'done',
  step: null,
  error: null,
  downloadMode: 'sections',
  keepDownloads: false,
  outputDir: 'D:/Videos/OwnClipping',
  createdAt: '2026-12-04T09:20:00+00:00',
  progress: {
    jobId: 'j1',
    status: 'done',
    step: null,
    clipIndex: null,
    clipCount: 1,
    percent: 100,
    stepFraction: null,
  },
  clips: [],
}

/** Mounts the whole app on a given path with the backend mocked as healthy. */
async function mountAt(path: string) {
  vi.spyOn(client, 'fetchHealth').mockResolvedValue({ status: 'ok', tools: {} })
  vi.spyOn(sourceClient, 'fetchCurrentSource').mockResolvedValue(video)
  const router = createAppRouter(createMemoryHistory())
  await router.push(path)
  const wrapper = mount(App, { global: { plugins: [createPinia(), createAppI18n(), router] } })
  await flushPromises()
  return { wrapper, router }
}

describe('App', () => {
  it('shows the first step with the permission note and no Back button', async () => {
    const { wrapper } = await mountAt('/')
    expect(wrapper.text()).toContain('Only use videos you own or have permission to use.')
    expect(wrapper.findAll('button').some((button) => button.text() === 'Back')).toBe(false)
    expect(wrapper.find('[aria-current="step"]').text()).toContain('Source')
  })

  it('walks from the video through Clips and Style to the results', async () => {
    vi.spyOn(clipSettingsClient, 'fetchClipSettings').mockResolvedValue(null)
    vi.spyOn(clipSettingsClient, 'saveClipSettings').mockImplementation(async (data) => data)
    vi.spyOn(styleClient, 'fetchStyle').mockResolvedValue(null)
    vi.spyOn(styleClient, 'saveStyle').mockImplementation(async (data) => data)
    vi.spyOn(jobClient, 'startJob').mockResolvedValue(finishedJob)
    vi.spyOn(jobClient, 'fetchAppSettings').mockResolvedValue({
      keepDownloads: false,
      myLanguage: 'auto',
      hideBadWords: true,
    })
    vi.spyOn(jobClient, 'fetchStorage').mockRejectedValue(new Error('not needed here'))
    vi.spyOn(jobClient, 'fetchJobHistory').mockResolvedValue([finishedJob])
    const { wrapper, router } = await mountAt('/source')
    for (const expected of ['/clips', '/style', '/results']) {
      await wrapper.find('.primary-button').trigger('click')
      await flushPromises()
      expect(router.currentRoute.value.path).toBe(expected)
    }
    expect(wrapper.find('.primary-button').text()).toBe('Open folder')
    await wrapper.find('.secondary-button').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/clips')
  })
})
