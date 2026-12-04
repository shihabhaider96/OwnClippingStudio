import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createAppI18n } from '@/i18n'
import { noCaptions, writingCaptions, writtenCaptions } from '../captionFixtures'
import CaptionStatusPanel from './CaptionStatusPanel.vue'

type Props = InstanceType<typeof CaptionStatusPanel>['$props']

/** Mounts the panel with the app texts; the fast model is chosen unless said otherwise. */
function render(props: Omit<Props, 'quality'> & { quality?: Props['quality'] }) {
  return mount(CaptionStatusPanel, {
    props: { quality: 'fast', ...props },
    global: { plugins: [createAppI18n()] },
  })
}

/** The button with exactly this text. */
function button(wrapper: ReturnType<typeof render>, text: string) {
  return wrapper.findAll('button').find((item) => item.text() === text)
}

describe('CaptionStatusPanel', () => {
  it('announces the bigger download when the better model is chosen and missing', () => {
    const wrapper = render({ captions: noCaptions, source: 'auto', quality: 'better' })
    expect(wrapper.text()).toContain('the speech model (about 490 MB) is downloaded once')
  })

  it('announces the one-time model download before writing', () => {
    const wrapper = render({ captions: { ...noCaptions, readyModels: [] }, source: 'auto' })
    expect(wrapper.text()).toContain('the speech model (about 150 MB) is downloaded once')
    expect(button(wrapper, 'Write captions')).toBeDefined()
    expect(button(wrapper, 'Edit captions')).toBeUndefined()
  })

  it('shows the model download with its progress', () => {
    const wrapper = render({
      captions: {
        ...writingCaptions,
        progress: { stage: 'downloading_model', clipNumber: 1, clipCount: 2, percent: 42 },
      },
      source: 'auto',
    })
    expect(wrapper.find('[role="progressbar"]').attributes('aria-valuenow')).toBe('42')
    expect(wrapper.text()).toContain('First time only')
  })

  it('asks before stopping', async () => {
    const wrapper = render({ captions: writingCaptions, source: 'auto' })
    expect(wrapper.text()).toContain('Clip 2 of 2: writing the words…')
    await button(wrapper, 'Stop')?.trigger('click')
    expect(wrapper.emitted('cancel')).toBeUndefined()
    await wrapper.find('dialog .text-button--danger').trigger('click')
    expect(wrapper.emitted('cancel')).toHaveLength(1)
  })

  it('counts the lines and offers to edit or rewrite them', () => {
    const wrapper = render({ captions: writtenCaptions, source: 'auto' })
    expect(wrapper.text()).toContain('3 caption lines are ready.')
    expect(button(wrapper, 'Write captions again')).toBeDefined()
    expect(button(wrapper, 'Edit captions')).toBeDefined()
  })

  it('says when the clips changed, and hides the editor', () => {
    const wrapper = render({
      captions: { ...writtenCaptions, outdated: true, clips: [] },
      source: 'auto',
    })
    expect(wrapper.text()).toContain('You changed the clips')
    expect(button(wrapper, 'Edit captions')).toBeUndefined()
  })

  it('explains a failure and a silent video', () => {
    const failed = render({
      captions: { ...noCaptions, status: 'failed', error: 'no_internet' },
      source: 'auto',
    })
    expect(failed.find('[role="alert"]').text()).toContain('No internet connection.')
    const silent = render({ captions: { ...noCaptions, status: 'done' }, source: 'auto' })
    expect(silent.text()).toContain('No speech was found.')
  })

  it('only offers the editor for typed captions', () => {
    const wrapper = render({ captions: noCaptions, source: 'own' })
    expect(button(wrapper, 'Write captions')).toBeUndefined()
    expect(button(wrapper, 'Edit captions')).toBeDefined()
  })
})
