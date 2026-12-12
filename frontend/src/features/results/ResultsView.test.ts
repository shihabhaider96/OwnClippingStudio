import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import { ApiError } from '@/core/api/client'
import * as client from '@/core/api/jobClient'
import * as thumbnailClient from '@/core/api/thumbnailClient'
import { makeThumbnail } from '@/features/thumbnails/thumbnailFixtures'
import { createAppI18n } from '@/i18n'
import { createAppRouter } from '@/router'
import ResultsView from './ResultsView.vue'
import { makeClip, makeJob, storage } from './resultsFixtures'
import { useJobStore } from './jobStore'

const running = makeJob(
  'running',
  [makeClip(1, 'done'), makeClip(2, 'running'), makeClip(3, 'queued')],
  45,
)
const finished = makeJob('done', [makeClip(1, 'done'), makeClip(2, 'done')], 100)
const partial = makeJob('done', [makeClip(1, 'done'), makeClip(2, 'failed')], 100)

/** Mounts the screen; `current` is the job already in the store, `latest` what a reload reads. */
async function mountView(current: client.JobData | null, latest: client.JobData | null = null) {
  const pinia = createPinia()
  setActivePinia(pinia)
  vi.spyOn(client, 'fetchLatestJob').mockResolvedValue(latest)
  vi.spyOn(client, 'fetchStorage').mockResolvedValue(storage)
  vi.spyOn(client, 'followJob').mockReturnValue(() => undefined)
  vi.spyOn(thumbnailClient, 'fetchThumbnails').mockResolvedValue({
    items: [makeThumbnail(1), makeThumbnail(2, { status: 'none', frameCount: 0, version: 0 })],
    busy: false,
  })
  useJobStore().job = current
  const router = createAppRouter(createMemoryHistory())
  await router.push('/results')
  const wrapper = mount(ResultsView, { global: { plugins: [pinia, createAppI18n(), router] } })
  await flushPromises()
  return { wrapper, router }
}

/** The button with exactly this text. */
function button(wrapper: VueWrapper, text: string) {
  const found = wrapper.findAll('button').find((item) => item.text() === text)
  if (!found) throw new Error(`No button "${text}"`)
  return found
}

describe('ResultsView while processing', () => {
  afterEach(() => vi.restoreAllMocks())

  it('shows the step, the percent, a calm hint and each clip with its own state', async () => {
    const { wrapper } = await mountView(running)
    expect(wrapper.text()).toContain('Creating clip 2 of 3…')
    expect(wrapper.text()).toContain('45%')
    expect(wrapper.find('[role="progressbar"]').attributes('aria-valuenow')).toBe('45')
    expect(wrapper.text()).toContain('You can leave this page')
    const rows = wrapper.findAll('.clip-list-item')
    expect(rows).toHaveLength(3)
    expect(rows[0].text()).toContain('Done')
    expect(rows[1].text()).toContain('Creating the clip')
    expect(rows[2].text()).toContain('Waiting')
  })

  it.each([
    ['downloading', 1, 'Downloading clip 1 of 3…'],
    ['finding_speaker', 2, 'Finding the speaker…'],
    ['downloading', null, 'Downloading the video…'],
  ] as const)('says what happens during %s', async (step, clipIndex, text) => {
    const job = makeJob('running', running.clips, 20)
    job.progress = { ...job.progress, step, clipIndex }
    const { wrapper } = await mountView(job)
    expect(wrapper.text()).toContain(text)
  })

  it('says "Getting ready" before the first step', async () => {
    const job = makeJob('queued', [makeClip(1, 'queued')], 0)
    const { wrapper } = await mountView(job)
    expect(wrapper.text()).toContain('Getting ready…')
  })

  it('asks before stopping and only stops after the person confirms', async () => {
    const { wrapper } = await mountView(running)
    const stop = vi
      .spyOn(client, 'cancelJob')
      .mockResolvedValue({ ...running, status: 'cancelled' })
    await button(wrapper, 'Cancel').trigger('click')
    expect(wrapper.text()).toContain('Stop creating clips?')
    expect(stop).not.toHaveBeenCalled()
    await button(wrapper, 'Keep going').trigger('click')
    expect(stop).not.toHaveBeenCalled()
    await button(wrapper, 'Cancel').trigger('click')
    await button(wrapper, 'Stop').trigger('click')
    await flushPromises()
    expect(stop).toHaveBeenCalledWith('j1')
  })

  it('disables the one primary button until the job is over', async () => {
    const { wrapper } = await mountView(running)
    expect(wrapper.findAll('.primary-button')).toHaveLength(1)
    expect(wrapper.find('.primary-button').attributes('disabled')).toBeDefined()
    expect(wrapper.text()).not.toContain('Make more clips')
  })
})

describe('ResultsView when done', () => {
  afterEach(() => vi.restoreAllMocks())

  it('celebrates, says where the clips are, and lists them with duration and size', async () => {
    const { wrapper } = await mountView(finished)
    expect(wrapper.text()).toContain('Your 2 clips are ready!')
    expect(wrapper.text()).toContain('Saved in D:/Videos/OwnClipping')
    const cards = wrapper.findAll('.clip-card')
    expect(cards).toHaveLength(2)
    expect(cards[0].text()).toContain('Clip 1')
    expect(cards[0].text()).toContain('0:00:30')
    expect(cards[0].text()).toContain('11.8 MB')
    expect(cards[0].find('img').attributes('src')).toBe('/api/jobs/j1/clips/1/thumbnail')
  })

  it('uses the singular for one clip', async () => {
    const { wrapper } = await mountView(makeJob('done', [makeClip(1, 'done')], 100))
    expect(wrapper.text()).toContain('Your 1 clip is ready!')
  })

  it("shows the storage note with free space and the size of today's clips", async () => {
    const { wrapper } = await mountView(finished)
    expect(wrapper.text()).toContain(
      'Storage: 120 GB free on this drive. Clips made today use 23.8 MB.',
    )
  })

  it('has "Open folder" as the one primary button and "Make more clips" as the secondary', async () => {
    const { wrapper, router } = await mountView(finished)
    expect(wrapper.findAll('.primary-button')).toHaveLength(1)
    const primary = wrapper.find('.primary-button')
    expect(primary.text()).toBe('Open folder')
    expect(primary.attributes('disabled')).toBeUndefined()
    const open = vi.spyOn(client, 'openFolder').mockResolvedValue()
    await primary.trigger('click')
    await flushPromises()
    expect(open).toHaveBeenCalledWith('j1', undefined)
    expect(router.currentRoute.value.path).toBe('/results')
    await button(wrapper, 'Make more clips').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/clips')
  })

  it('plays a clip in the modal player and closes it again', async () => {
    const { wrapper } = await mountView(finished)
    expect(wrapper.find('video').exists()).toBe(false)
    await wrapper.find('button[aria-label="Play clip 2"]').trigger('click')
    expect(wrapper.find('video').attributes('src')).toBe('/api/jobs/j1/clips/2/file')
    await wrapper.find('button[aria-label="Close player"]').trigger('click')
    expect(wrapper.find('video').exists()).toBe(false)
  })

  it('downloads a clip through the attachment address', async () => {
    const { wrapper } = await mountView(finished)
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    const cards = wrapper.findAll('.clip-card')
    await button(cards[0] as unknown as VueWrapper, 'Download').trigger('click')
    expect(click).toHaveBeenCalledOnce()
    expect(click.mock.contexts[0]).toMatchObject({
      href: expect.stringContaining('/api/jobs/j1/clips/1/file?download=true'),
    })
  })

  it('opens the folder with one clip highlighted', async () => {
    const { wrapper } = await mountView(finished)
    const open = vi.spyOn(client, 'openFolder').mockResolvedValue()
    const cards = wrapper.findAll('.clip-card')
    await button(cards[1] as unknown as VueWrapper, 'Open folder').trigger('click')
    expect(open).toHaveBeenCalledWith('j1', 2)
  })

  it('deletes a clip only after the person confirms', async () => {
    const { wrapper } = await mountView(finished)
    const remove = vi
      .spyOn(client, 'deleteClip')
      .mockResolvedValue(makeJob('done', [makeClip(1, 'deleted'), makeClip(2, 'done')], 100))
    await button(wrapper.findAll('.clip-card')[0] as unknown as VueWrapper, 'Delete').trigger(
      'click',
    )
    expect(wrapper.text()).toContain('Delete this clip?')
    expect(remove).not.toHaveBeenCalled()
    await button(wrapper, 'Keep it').trigger('click')
    expect(remove).not.toHaveBeenCalled()
    await button(wrapper.findAll('.clip-card')[0] as unknown as VueWrapper, 'Delete').trigger(
      'click',
    )
    await button(wrapper, 'Delete clip').trigger('click')
    await flushPromises()
    expect(remove).toHaveBeenCalledWith('j1', 1)
    expect(wrapper.findAll('.clip-card')).toHaveLength(1)
    expect(wrapper.text()).toContain('Your 1 clip is ready!')
  })

  it('offers Try again for failed clips, one by one and all together', async () => {
    const { wrapper } = await mountView(partial)
    expect(wrapper.text()).toContain('1 of 2 clips are ready')
    expect(wrapper.text()).toContain('1 clip could not be made')
    expect(wrapper.text()).toContain('No internet connection.')
    const retry = vi
      .spyOn(client, 'retryClips')
      .mockResolvedValue(makeJob('queued', partial.clips, 50))
    await button(wrapper, 'Try again').trigger('click')
    expect(retry).toHaveBeenCalledWith('j1', 2)
    await flushPromises()
    retry.mockClear()
  })

  it('retries all failed clips from the banner', async () => {
    const { wrapper } = await mountView(partial)
    const retry = vi
      .spyOn(client, 'retryClips')
      .mockResolvedValue(makeJob('queued', partial.clips, 50))
    await button(wrapper, 'Try failed clips again').trigger('click')
    expect(retry).toHaveBeenCalledWith('j1', undefined)
  })

  it('says so when a finished clip lost its file', async () => {
    const job = makeJob('done', [makeClip(1, 'done', { fileMissing: true, sizeBytes: null })], 100)
    const { wrapper } = await mountView(job)
    expect(wrapper.text()).toContain('The file was moved or deleted')
    expect(wrapper.find('button[aria-label="Play clip 1"]').exists()).toBe(false)
  })

  it('explains a failed action instead of swallowing it', async () => {
    const { wrapper } = await mountView(partial)
    vi.spyOn(client, 'retryClips').mockRejectedValue(new ApiError(409, 'x', 'job_running'))
    await button(wrapper, 'Try failed clips again').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Another job is still running')
  })

  it('shows a clear message when no clip could be made', async () => {
    const job = makeJob('failed', [makeClip(1, 'failed')], 100, 'all_clips_failed')
    const { wrapper } = await mountView(job)
    expect(wrapper.text()).toContain('No clips could be made')
    expect(wrapper.text()).toContain('No clip could be made.')
  })

  it('says "Stopped" for a cancelled job and keeps the clips that were finished', async () => {
    const job = makeJob('cancelled', [makeClip(1, 'done'), makeClip(2, 'cancelled')], 50)
    const { wrapper } = await mountView(job)
    expect(wrapper.text()).toContain('safe on your PC')
    expect(wrapper.findAll('.clip-card')).toHaveLength(1)
  })

  it('shows the empty state when every clip was deleted', async () => {
    const job = makeJob('done', [makeClip(1, 'deleted')], 100)
    const { wrapper } = await mountView(job)
    expect(wrapper.text()).toContain('All clips were deleted')
  })
})

describe('ResultsView after a reload', () => {
  afterEach(() => vi.restoreAllMocks())

  it('reads the latest job from the backend', async () => {
    const { wrapper } = await mountView(null, finished)
    expect(wrapper.text()).toContain('Your 2 clips are ready!')
    expect(wrapper.text()).toContain('Storage:')
  })

  it('explains when there is no job yet', async () => {
    const { wrapper } = await mountView(null, null)
    expect(wrapper.text()).toContain('No clips here')
  })
})

describe('ResultsView thumbnails', () => {
  afterEach(() => vi.restoreAllMocks())

  it('shows the upload help, offers the missing ones and a download where there is one', async () => {
    const make = vi
      .spyOn(thumbnailClient, 'makeThumbnails')
      .mockResolvedValue({ items: [makeThumbnail(1), makeThumbnail(2)], busy: false })
    const { wrapper } = await mountView(finished)
    expect(wrapper.text()).toContain('Upload in YouTube Studio: Content → Shorts')
    const downloads = wrapper.findAll('button').filter((b) => b.text() === 'Download thumbnail')
    expect(downloads).toHaveLength(1)
    await button(wrapper, 'Make thumbnails for all clips').trigger('click')
    await flushPromises()
    expect(make).toHaveBeenCalledWith('j1', undefined)
    expect(wrapper.text()).toContain('Every clip has a thumbnail.')
  })

  it('opens the editor with the frames, looks and words of a clip', async () => {
    const { wrapper } = await mountView(finished)
    await button(wrapper, 'Thumbnail').trigger('click')
    expect(wrapper.text()).toContain('Thumbnail for clip 1')
    expect(wrapper.findAll('.image-choice__item')).toHaveLength(4)
    expect(wrapper.text()).toContain('Face zoom + text')
    expect(wrapper.find('img.thumbnail-editor__preview').attributes('src')).toBe(
      '/api/jobs/j1/clips/1/shorts-thumbnail?v=1',
    )
  })
})
