import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { createAppI18n } from '@/i18n'
import { maskedClips, writtenCaptions } from '../captionFixtures'
import CaptionEditorPanel from './CaptionEditorPanel.vue'

/** Mounts the editor over two written clips. */
function render(save = vi.fn().mockResolvedValue(true)) {
  const wrapper = mount(CaptionEditorPanel, {
    props: { titleId: 't', clips: writtenCaptions.clips, save },
    global: { plugins: [createAppI18n()] },
  })
  return { wrapper, save }
}

/** The button with exactly this text. */
function button(wrapper: ReturnType<typeof render>['wrapper'], text: string) {
  const found = wrapper.findAll('button').find((item) => item.text() === text)
  if (!found) throw new Error(`No button ${text}`)
  return found
}

describe('CaptionEditorPanel', () => {
  it('lists the lines of the chosen clip, each reading in its own direction', async () => {
    const { wrapper } = render()
    expect(wrapper.findAll('.caption-line__text').map((item) => item.attributes('dir'))).toEqual([
      'auto',
      'auto',
    ])
    await button(wrapper, 'Clip 2').trigger('click')
    expect(wrapper.findAll('.caption-line')).toHaveLength(1)
  })

  it('saves a fixed word without moving the line', async () => {
    const { wrapper, save } = render()
    await wrapper.findAll('.caption-line')[1].trigger('click')
    const [text] = wrapper.findAll('input')
    expect(text.attributes('dir')).toBe('auto')
    await text.setValue('یہ ہماری پرانی ویڈیو ہے۔')
    await button(wrapper, 'Save caption').trigger('click')
    await flushPromises()
    // The exact start (1680 ms) is kept although the field only shows whole seconds.
    expect(save).toHaveBeenCalledWith(1, 1, 'یہ ہماری پرانی ویڈیو ہے۔', 1680)
    expect(wrapper.find('input').exists()).toBe(false)
  })

  it('moves a line when a new time is typed', async () => {
    const { wrapper, save } = render()
    await wrapper.findAll('.caption-line')[0].trigger('click')
    const time = wrapper.findAll('input')[1]
    await time.setValue('12')
    await time.trigger('blur')
    await button(wrapper, 'Save caption').trigger('click')
    expect(save).toHaveBeenCalledWith(1, 0, 'Welcome back to the channel.', 12000)
  })

  it('adds a line after the last one and cannot save it blank', async () => {
    const { wrapper, save } = render()
    await button(wrapper, 'Add a caption').trigger('click')
    expect(button(wrapper, 'Save caption').attributes('disabled')).toBeDefined()
    await wrapper.find('input').setValue('The end')
    await button(wrapper, 'Save caption').trigger('click')
    expect(save).toHaveBeenCalledWith(1, null, 'The end', 4000)
  })

  it('deletes a line, and keeps it open when that fails', async () => {
    const { wrapper, save } = render(vi.fn().mockResolvedValue(false))
    await wrapper.findAll('.caption-line')[0].trigger('click')
    await button(wrapper, 'Delete caption').trigger('click')
    await flushPromises()
    expect(save).toHaveBeenCalledWith(1, 0, '', 0)
    expect(wrapper.find('input').exists()).toBe(true)
  })

  it('lists masked words and shows or hides one on request', async () => {
    const uncensor = vi.fn().mockResolvedValue(true)
    const wrapper = mount(CaptionEditorPanel, {
      props: {
        titleId: 't',
        clips: maskedClips,
        save: vi.fn(),
        hideBadWords: true,
        uncensor,
      },
      global: { plugins: [createAppI18n()] },
    })
    await button(wrapper, 'Show f***').trigger('click')
    expect(uncensor).toHaveBeenCalledWith(1, 'fuck', true)
    await button(wrapper, 'Hide bastard').trigger('click')
    expect(uncensor).toHaveBeenCalledWith(1, 'bastard', false)
  })

  it('shows no masked words when the switch is off', () => {
    const wrapper = mount(CaptionEditorPanel, {
      props: { titleId: 't', clips: maskedClips, save: vi.fn(), hideBadWords: false },
      global: { plugins: [createAppI18n()] },
    })
    expect(wrapper.find('.caption-editor__masked').exists()).toBe(false)
  })
})
