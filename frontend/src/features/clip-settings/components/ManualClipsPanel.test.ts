import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createAppI18n } from '@/i18n'
import ManualClipsPanel from './ManualClipsPanel.vue'

/** Mounts the panel for a 10 minute video with two clips. */
function mountPanel(extra: Record<string, unknown> = {}) {
  return mount(ManualClipsPanel, {
    props: {
      clips: [
        { start: 0, end: 30 },
        { start: 60, end: 90 },
      ],
      totalSeconds: 600,
      selectedIndex: null,
      errors: [null, null],
      ...extra,
    } as never,
    global: { plugins: [createAppI18n()] },
  })
}

describe('ManualClipsPanel', () => {
  it('shows an empty message and an Add clip button without clips', async () => {
    const wrapper = mountPanel({ clips: [], errors: [] })
    expect(wrapper.text()).toContain('No clips yet.')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Add clip')
      ?.trigger('click')
    expect(wrapper.emitted('add')).toHaveLength(1)
  })

  it('selects a clip when it is clicked (so the preview seeks to it)', async () => {
    const wrapper = mountPanel()
    await wrapper.findAll('.manual-clips__pick')[1].trigger('click')
    expect(wrapper.emitted('select')?.[0]).toEqual([1])
  })

  it('shows the editor with a timeline and both time fields for the selected clip', () => {
    const wrapper = mountPanel({ selectedIndex: 1 })
    expect(wrapper.text()).toContain('Editing clip 2')
    expect(wrapper.findAll('input[type="range"]')).toHaveLength(2)
    const values = wrapper
      .findAll<HTMLInputElement>('input[type="text"]')
      .map((f) => f.element.value)
    expect(values).toEqual(['0:01:00', '0:01:30'])
  })

  it('reports a typed end time', async () => {
    const wrapper = mountPanel({ selectedIndex: 0 })
    const end = wrapper.findAll<HTMLInputElement>('input[type="text"]')[1]
    await end.setValue('0:00:45')
    await end.trigger('blur')
    expect(wrapper.emitted('update')?.[0]).toEqual([0, { end: 45 }])
  })

  it('reports a dragged timeline handle', async () => {
    const wrapper = mountPanel({ selectedIndex: 0 })
    await wrapper.findAll('input[type="range"]')[0].setValue('10')
    expect(wrapper.emitted('update')?.[0]).toEqual([0, { start: 10 }])
  })

  it('shows the problem of a clip', () => {
    const wrapper = mountPanel({ selectedIndex: 0, errors: ['clip_not_before_end', null] })
    expect(wrapper.text()).toContain('The end must be after the start.')
  })

  it('asks before deleting and deletes only after confirming', async () => {
    const wrapper = mountPanel()
    await wrapper.find('button[aria-label="Delete clip 2"]').trigger('click')
    expect(wrapper.text()).toContain('Delete this clip?')
    expect(wrapper.emitted('remove')).toBeUndefined()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Keep clip')
      ?.trigger('click')
    expect(wrapper.emitted('remove')).toBeUndefined()
    await wrapper.find('button[aria-label="Delete clip 2"]').trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Delete clip')
      ?.trigger('click')
    expect(wrapper.emitted('remove')?.[0]).toEqual([1])
  })

  it('stops adding at 100 clips', () => {
    const many = Array.from({ length: 100 }, (_, i) => ({ start: i, end: i + 1 }))
    const wrapper = mountPanel({ clips: many, errors: many.map(() => null) })
    const add = wrapper.findAll('button').find((b) => b.text() === 'Add clip')
    expect(add?.attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('limit of 100 clips')
  })
})
