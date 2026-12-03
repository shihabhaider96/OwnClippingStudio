import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import { ApiError } from '@/core/api/client'
import * as clipClient from '@/core/api/clipSettingsClient'
import * as jobs from '@/core/api/jobClient'
import type { SourceInfo } from '@/core/api/sourceClient'
import * as client from '@/core/api/styleClient'
import { useSourceStore } from '@/features/source/sourceStore'
import { createAppI18n } from '@/i18n'
import { createAppRouter } from '@/router'
import { styleVideo } from './styleFixtures'
import StyleView from './StyleView.vue'

/** A job the backend just accepted (already finished, so nothing is followed). */
const job: jobs.JobData = {
  id: 'j1',
  title: 'Talk',
  status: 'done',
  step: null,
  error: null,
  downloadMode: 'sections',
  keepDownloads: false,
  outputDir: 'D:/Videos/OwnClipping',
  progress: {
    jobId: 'j1',
    status: 'done',
    step: null,
    clipIndex: null,
    clipCount: 4,
    percent: 100,
    stepFraction: null,
  },
  clips: [],
}

/** Mounts the screen with real stores, router and texts; `source` is the chosen video. */
async function mountView(source: SourceInfo | null) {
  const pinia = createPinia()
  setActivePinia(pinia)
  vi.spyOn(clipClient, 'fetchClipSettings').mockResolvedValue(null)
  vi.spyOn(clipClient, 'saveClipSettings').mockImplementation(async (data) => data)
  vi.spyOn(client, 'fetchStyle').mockResolvedValue(null)
  vi.spyOn(client, 'saveStyle').mockImplementation(async (data) => data)
  vi.spyOn(client, 'cancelPreview').mockResolvedValue()
  useSourceStore().source = source
  const router = createAppRouter(createMemoryHistory())
  await router.push('/style')
  const wrapper = mount(StyleView, { global: { plugins: [pinia, createAppI18n(), router] } })
  await flushPromises()
  return wrapper
}

/** The template card with this title. */
function card(wrapper: Awaited<ReturnType<typeof mountView>>, title: string) {
  const found = wrapper
    .findAll('.option-card')
    .find((item) => item.find('.option-card__title').text() === title)
  if (!found) throw new Error(`No card ${title}`)
  return found
}

describe('StyleView', () => {
  afterEach(() => vi.restoreAllMocks())

  it('asks for a video first when none is chosen, and blocks Create', async () => {
    const wrapper = await mountView(null)
    expect(wrapper.text()).toContain('Choose a video first')
    expect(wrapper.find('.primary-button').attributes('disabled')).toBeDefined()
  })

  it('works at once: no style chosen and one "Create N clips" button', async () => {
    const wrapper = await mountView(styleVideo)
    expect(wrapper.findAll('.primary-button')).toHaveLength(1)
    expect(wrapper.find('.primary-button').text()).toBe('Create 4 clips')
    expect(wrapper.find('.primary-button').attributes('disabled')).toBeUndefined()
    expect(wrapper.findAll('.option-card')).toHaveLength(9)
    expect(wrapper.find('input').exists()).toBe(false)
    expect(wrapper.text()).toContain('Pick an intro or an outro to see a preview here.')
  })

  it('shows a limited text field only for templates with text', async () => {
    const wrapper = await mountView(styleVideo)
    await card(wrapper, 'Hook text').trigger('click')
    const input = wrapper.find('input')
    expect(input.attributes('maxlength')).toBe('40')
    expect(input.attributes('placeholder')).toBe('Wait for it…')
    await input.setValue('Look at this')
    expect(wrapper.text()).toContain('Characters: 12 / 40')
    await card(wrapper, 'Zoom punch-in').trigger('click')
    expect(wrapper.find('input').exists()).toBe(false)
  })

  it('saves the style, starts the job and opens Results on "Create"', async () => {
    const wrapper = await mountView(styleVideo)
    const start = vi.spyOn(jobs, 'startJob').mockResolvedValue(job)
    vi.spyOn(jobs, 'fetchStorage').mockRejectedValue(new Error('not needed'))
    await card(wrapper, 'Fade out').trigger('click')
    await wrapper.find('.primary-button').trigger('click')
    await flushPromises()
    expect(client.saveStyle).toHaveBeenLastCalledWith(
      expect.objectContaining({ outro: 'fade_out' }),
    )
    expect(start).toHaveBeenCalledOnce()
    expect(wrapper.vm.$router.currentRoute.value.name).toBe('results')
  })

  it('does not start a job when the style could not be saved', async () => {
    const wrapper = await mountView(styleVideo)
    const start = vi.spyOn(jobs, 'startJob')
    vi.mocked(client.saveStyle).mockRejectedValue(new Error('boom'))
    await wrapper.find('.primary-button').trigger('click')
    await flushPromises()
    expect(start).not.toHaveBeenCalled()
    expect(wrapper.find('[role="alert"]').text()).toContain('style could not be saved')
  })

  it('stays here and explains when the disk is too small', async () => {
    const wrapper = await mountView(styleVideo)
    vi.spyOn(jobs, 'startJob').mockRejectedValue(
      new ApiError(507, 'full', 'not_enough_space', 'needed=3221225472;free=1073741824'),
    )
    await wrapper.find('.primary-button').trigger('click')
    await flushPromises()
    expect(wrapper.vm.$router.currentRoute.value.name).toBe('style')
    expect(wrapper.text()).toContain('3 GB are needed but only 1 GB are free')
  })
})
