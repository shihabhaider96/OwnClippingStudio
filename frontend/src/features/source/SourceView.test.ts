import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import { ApiError } from '@/core/api/client'
import * as client from '@/core/api/sourceClient'
import type { SourceInfo } from '@/core/api/sourceClient'
import { createAppI18n } from '@/i18n'
import { createAppRouter } from '@/router'
import SourceView from './SourceView.vue'

const video: SourceInfo = {
  id: 'a1',
  kind: 'link',
  title: 'Four hour lecture',
  channel: 'Uni',
  durationSeconds: 4 * 3600 + 5,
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
  fileName: null,
  fileSizeBytes: null,
  folder: null,
  filePath: null,
}

/** Mounts the Source screen with real stores, router and texts. */
async function mountView() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createAppRouter(createMemoryHistory())
  await router.push('/source')
  const wrapper = mount(SourceView, { global: { plugins: [pinia, createAppI18n(), router] } })
  await flushPromises()
  return wrapper
}

/** Types a link and leaves the field, which checks it. */
async function checkLink(wrapper: Awaited<ReturnType<typeof mountView>>, link: string) {
  await wrapper.find('input').setValue(link)
  await wrapper.find('input').trigger('blur')
  await flushPromises()
}

describe('SourceView', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('shows the note, the file option and a disabled "Next: Choose clips" at first', async () => {
    const wrapper = await mountView()
    expect(wrapper.text()).toContain('Only use videos you own or have permission to use.')
    expect(wrapper.text()).toContain('Use a file from my PC')
    const primary = wrapper.find('.primary-button')
    expect(primary.text()).toBe('Next: Choose clips')
    expect(primary.attributes('disabled')).toBeDefined()
  })

  it('shows a loading state, then the video card with h:mm:ss length, and enables Next', async () => {
    let finish: (source: SourceInfo) => void = () => {}
    vi.spyOn(client, 'readLink').mockReturnValue(new Promise((resolve) => (finish = resolve)))
    const wrapper = await mountView()
    await wrapper.find('input').setValue('https://a.com/v')
    await wrapper.find('input').trigger('blur')
    expect(wrapper.find('.loading-state').text()).toContain('Reading video details')
    finish(video)
    await flushPromises()
    expect(wrapper.text()).toContain('Four hour lecture')
    expect(wrapper.text()).toContain('By Uni')
    expect(wrapper.text()).toContain('4:00:05')
    expect(wrapper.find('.primary-button').attributes('disabled')).toBeUndefined()
  })

  it('tells the person a live stream must end first and keeps Next disabled', async () => {
    vi.spyOn(client, 'readLink').mockResolvedValue({
      ...video,
      liveStatus: 'is_live',
      isClippable: false,
      durationSeconds: null,
    })
    const wrapper = await mountView()
    await checkLink(wrapper, 'https://a.com/live')
    expect(wrapper.text()).toContain('This stream is still live. Clips can be made after it ends.')
    expect(wrapper.find('.primary-button').attributes('disabled')).toBeDefined()
  })

  it('treats a finished live stream like a normal video', async () => {
    vi.spyOn(client, 'readLink').mockResolvedValue({ ...video, liveStatus: 'was_live' })
    const wrapper = await mountView()
    await checkLink(wrapper, 'https://a.com/v')
    expect(wrapper.text()).not.toContain('still live')
    expect(wrapper.text()).toContain('Finished live stream')
    expect(wrapper.find('.primary-button').attributes('disabled')).toBeUndefined()
  })

  it.each([
    ['invalid_link', 'does not look like a video link'],
    ['unavailable', 'private or was removed'],
    ['login_required', 'This video needs a login, which this app does not use'],
    ['unsupported_site', 'This site is not supported'],
    ['no_internet', 'No internet connection'],
  ])('shows a friendly message for %s', async (code, text) => {
    vi.spyOn(client, 'readLink').mockRejectedValue(new ApiError(400, 'x', code, 'raw'))
    const wrapper = await mountView()
    await checkLink(wrapper, 'https://a.com/v')
    expect(wrapper.find('[role="alert"]').text()).toContain(text)
    expect(wrapper.text()).toContain('Technical details')
  })

  it('offers "Update yt-dlp" when the reader is outdated and runs the update', async () => {
    const readLink = vi.spyOn(client, 'readLink')
    readLink.mockRejectedValueOnce(new ApiError(502, 'x', 'ytdlp_outdated'))
    readLink.mockResolvedValueOnce(video)
    const update = vi.spyOn(client, 'updateYtDlp').mockResolvedValue('2099.01.01')
    const wrapper = await mountView()
    await checkLink(wrapper, 'https://a.com/v')
    const button = wrapper.findAll('button').find((b) => b.text() === 'Update yt-dlp')
    await button?.trigger('click')
    await flushPromises()
    expect(update).toHaveBeenCalled()
    expect(wrapper.text()).toContain('yt-dlp was updated to version 2099.01.01.')
    expect(wrapper.text()).toContain('Four hour lecture')
  })

  it('uses a file from the PC through the file dialog', async () => {
    vi.spyOn(client, 'pickLocalFile').mockResolvedValue({
      ...video,
      kind: 'file',
      url: null,
      channel: null,
      title: 'holiday',
      fileName: 'holiday.mp4',
      fileSizeBytes: 2048,
      folder: 'D:/Videos',
      filePath: 'D:/Videos/holiday.mp4',
    })
    const wrapper = await mountView()
    wrapper.find('input').element.value = 'https://old.example/v'
    await wrapper.find('input').trigger('input')
    const button = wrapper.findAll('button').find((b) => b.text() === 'Use a file from my PC')
    await button?.trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('holiday.mp4')
    expect(wrapper.text()).toContain('Folder D:/Videos')
    expect(wrapper.text()).toContain('Size 2 KB')
    expect(wrapper.find<HTMLInputElement>('input').element.value).toBe('')
    expect(wrapper.find('video').exists()).toBe(true)
  })

  it('lets the person choose another video', async () => {
    vi.spyOn(client, 'readLink').mockResolvedValue(video)
    vi.spyOn(client, 'clearCurrentSource').mockResolvedValue()
    const wrapper = await mountView()
    await checkLink(wrapper, 'https://a.com/v')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Choose another video')
      ?.trigger('click')
    await flushPromises()
    expect(wrapper.text()).not.toContain('Four hour lecture')
    expect((wrapper.find('input').element as HTMLInputElement).value).toBe('')
  })
})
