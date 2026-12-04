import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import * as captionClient from '@/core/api/captionClient'
import { ApiError } from '@/core/api/client'
import * as clipClient from '@/core/api/clipSettingsClient'
import * as jobs from '@/core/api/jobClient'
import type { SourceInfo } from '@/core/api/sourceClient'
import * as client from '@/core/api/styleClient'
import { noCaptions, writingCaptions, writtenCaptions } from '@/features/captions/captionFixtures'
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
  createdAt: '2026-12-04T09:20:00+00:00',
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
async function mountView(source: SourceInfo | null, captions = noCaptions) {
  const pinia = createPinia()
  setActivePinia(pinia)
  vi.spyOn(clipClient, 'fetchClipSettings').mockResolvedValue(null)
  vi.spyOn(clipClient, 'saveClipSettings').mockImplementation(async (data) => data)
  vi.spyOn(client, 'fetchStyle').mockResolvedValue(null)
  vi.spyOn(client, 'saveStyle').mockImplementation(async (data) => data)
  vi.spyOn(client, 'cancelPreview').mockResolvedValue()
  vi.spyOn(captionClient, 'fetchCaptions').mockResolvedValue(captions)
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

/** The button, chip or segment with exactly this text. */
function button(wrapper: Awaited<ReturnType<typeof mountView>>, text: string) {
  const found = wrapper.findAll('button').find((item) => item.text() === text)
  if (!found) throw new Error(`No button ${text}`)
  return found
}

describe('StyleView', () => {
  // The delayed saves of one test must not arrive in the next one.
  beforeEach(() => vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] }))
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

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
    expect(wrapper.findAll('.option-card')).toHaveLength(14)
    expect(wrapper.find('input').exists()).toBe(false)
    expect(wrapper.text()).toContain('Pick an intro, an outro or captions to see a preview here.')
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

  it('writes captions only after saving the chosen language', async () => {
    const wrapper = await mountView(styleVideo)
    const generate = vi.spyOn(captionClient, 'generateCaptions').mockResolvedValue(writtenCaptions)
    await card(wrapper, 'Classic').trigger('click')
    await button(wrapper, 'Urdu').trigger('click')
    await button(wrapper, 'Write captions').trigger('click')
    await flushPromises()
    expect(client.saveStyle).toHaveBeenLastCalledWith(
      expect.objectContaining({
        captions: expect.objectContaining({ template: 'classic', language: 'ur' }),
      }),
    )
    expect(generate).toHaveBeenCalledOnce()
    expect(wrapper.text()).toContain('3 caption lines are ready.')
  })

  it('asks before creating clips with captions on but nothing to show', async () => {
    const wrapper = await mountView(styleVideo)
    const start = vi.spyOn(jobs, 'startJob').mockResolvedValue(job)
    vi.spyOn(jobs, 'fetchStorage').mockRejectedValue(new Error('not needed'))
    await card(wrapper, 'Boxed').trigger('click')
    await wrapper.find('.primary-button').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('No captions yet')
    expect(start).not.toHaveBeenCalled()
    await button(wrapper, 'Create without captions').trigger('click')
    await flushPromises()
    expect(start).toHaveBeenCalledOnce()
    expect(wrapper.vm.$router.currentRoute.value.name).toBe('results')
  })

  it('creates at once when the captions are ready', async () => {
    const wrapper = await mountView(styleVideo, writtenCaptions)
    const start = vi.spyOn(jobs, 'startJob').mockResolvedValue(job)
    vi.spyOn(jobs, 'fetchStorage').mockRejectedValue(new Error('not needed'))
    await card(wrapper, 'Classic').trigger('click')
    await wrapper.find('.primary-button').trigger('click')
    await flushPromises()
    expect(start).toHaveBeenCalledOnce()
  })

  it('blocks Create while captions are being written', async () => {
    vi.spyOn(captionClient, 'followCaptions').mockReturnValue(() => undefined)
    const wrapper = await mountView(styleVideo, writingCaptions)
    await card(wrapper, 'Classic').trigger('click')
    expect(wrapper.find('.primary-button').attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('Wait until the captions are written, or stop them.')
  })

  it('opens the editor for typed captions with a right-to-left aware field', async () => {
    const wrapper = await mountView(styleVideo)
    const own = vi.spyOn(captionClient, 'startOwnCaptions').mockResolvedValue(writtenCaptions)
    await card(wrapper, 'Classic').trigger('click')
    await button(wrapper, 'I will type them').trigger('click')
    await button(wrapper, 'Edit captions').trigger('click')
    await flushPromises()
    expect(own).toHaveBeenCalledOnce()
    expect(wrapper.find('dialog[open] .caption-line__text').attributes('dir')).toBe('auto')
    await button(wrapper, 'Add a caption').trigger('click')
    expect(wrapper.find('dialog[open] input').attributes('dir')).toBe('auto')
  })
})
