import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import * as client from '@/core/api/clipSettingsClient'
import type { SourceInfo } from '@/core/api/sourceClient'
import { useSourceStore } from '@/features/source/sourceStore'
import { createAppI18n } from '@/i18n'
import { createAppRouter } from '@/router'
import ClipSettingsView from './ClipSettingsView.vue'

const video: SourceInfo = {
  id: 'v1',
  kind: 'link',
  title: 'Talk',
  channel: null,
  durationSeconds: 100,
  thumbnailUrl: null,
  liveStatus: 'not_live',
  isClippable: true,
  url: 'https://a.com/v',
  youtubeVideoId: null,
  extractor: 'Generic',
  availableHeights: [],
  width: 1920,
  height: 1080,
  isVertical: false,
}

/** Mounts the screen with real stores, router and texts; `source` is the chosen video. */
async function mountView(source: SourceInfo | null) {
  const pinia = createPinia()
  setActivePinia(pinia)
  vi.spyOn(client, 'fetchClipSettings').mockResolvedValue(null)
  vi.spyOn(client, 'saveClipSettings').mockImplementation(async (data) => data)
  useSourceStore().source = source
  const router = createAppRouter(createMemoryHistory())
  await router.push('/clips')
  const wrapper = mount(ClipSettingsView, { global: { plugins: [pinia, createAppI18n(), router] } })
  await flushPromises()
  return wrapper
}

describe('ClipSettingsView', () => {
  beforeEach(() => vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] }))
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('asks for a video first when none is chosen, and blocks Next', async () => {
    const wrapper = await mountView(null)
    expect(wrapper.text()).toContain('Choose a video first')
    expect(wrapper.find('.primary-button').attributes('disabled')).toBeDefined()
  })

  it('shows smart defaults, the live clip list, a summary and one "Next: Style" button', async () => {
    const wrapper = await mountView(video)
    expect(wrapper.findAll('.primary-button')).toHaveLength(1)
    expect(wrapper.find('.primary-button').text()).toBe('Next: Style')
    expect(wrapper.find('.primary-button').attributes('disabled')).toBeUndefined()
    expect(wrapper.text()).toContain('Clip 1: 00:00 – 00:30')
    expect(wrapper.text()).toContain('The last clip is only 0:00:10 long')
    expect(wrapper.find('[role="status"].clip-settings__summary').text()).toBe(
      '4 clips of 0:00:30 each, Fit with blur',
    )
  })

  it('switches to manual mode and lists the first clip for editing', async () => {
    const wrapper = await mountView(video)
    const manual = wrapper.findAll('[role="radio"]').find((r) => r.text() === 'Manual')
    await manual?.trigger('click')
    expect(wrapper.text()).toContain('Editing clip 1')
    expect(wrapper.find('[role="status"].clip-settings__summary').text()).toBe(
      '1 clip, 0:00:30 in total, Fit with blur',
    )
  })

  it('saves a change after a short pause', async () => {
    const wrapper = await mountView(video)
    const save = vi.mocked(client.saveClipSettings)
    save.mockClear()
    await wrapper.findAll('.option-card')[3].trigger('click')
    await vi.advanceTimersByTimeAsync(300)
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ outputMode: 'center_crop' }))
  })

  it('shows the 9:16 still of the first clip once the settings are valid', async () => {
    const wrapper = await mountView(video)
    await vi.advanceTimersByTimeAsync(400)
    const image = wrapper.find('img.frame-preview__image')
    expect(image.attributes('src')).toBe('/api/preview/frame?seconds=0&mode=fit_blur&position=50')
  })

  it('hides the vertical formats for a vertical video', async () => {
    const wrapper = await mountView({ ...video, width: 720, height: 1280, isVertical: true })
    expect(wrapper.findAll('.option-card')).toHaveLength(1)
    expect(wrapper.text()).toContain('already vertical')
  })

  it('tells the person when the settings could not be saved', async () => {
    const wrapper = await mountView(video)
    vi.mocked(client.saveClipSettings).mockRejectedValue(new Error('boom'))
    await wrapper.findAll('.option-card')[0].trigger('click')
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()
    expect(wrapper.find('[role="alert"]').text()).toContain('could not be saved')
  })
})
