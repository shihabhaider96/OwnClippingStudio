import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createAppI18n } from '@/i18n'
import OutputFormatPanel from './OutputFormatPanel.vue'

/** Mounts the panel. */
function mountPanel(props: Record<string, unknown> = {}) {
  return mount(OutputFormatPanel, {
    props: { mode: 'fit_blur', cropPosition: 50, verticalSource: false, ...props } as never,
    global: { plugins: [createAppI18n()] },
  })
}

describe('OutputFormatPanel', () => {
  it('offers the four formats, each with a helper line, Fit with blur chosen', () => {
    const cards = mountPanel().findAll('.option-card')
    expect(cards.map((c) => c.find('.option-card__title').text())).toEqual([
      'Original',
      'Fit with blur',
      'Follow the person',
      'Center crop',
    ])
    expect(cards.every((c) => c.find('.option-card__description').text().length > 0)).toBe(true)
    expect(cards[1].attributes('aria-pressed')).toBe('true')
  })

  it('reports the chosen format', async () => {
    const wrapper = mountPanel()
    await wrapper.findAll('.option-card')[3].trigger('click')
    expect(wrapper.emitted('mode')?.[0]).toEqual(['center_crop'])
  })

  it('shows the Left-Right position slider for center crop and follow the person', async () => {
    expect(mountPanel().find('input[type="range"]').exists()).toBe(false)
    const wrapper = mountPanel({ mode: 'center_crop', cropPosition: 30 })
    const slider = wrapper.find<HTMLInputElement>('input[type="range"]')
    expect(slider.element.value).toBe('30')
    expect(wrapper.text()).toContain('Left')
    expect(wrapper.text()).toContain('Right')
    await slider.setValue('80')
    expect(wrapper.emitted('position')?.[0]).toEqual([80])
    expect(mountPanel({ mode: 'follow_person' }).find('input[type="range"]').exists()).toBe(true)
    expect(mountPanel({ mode: 'fit_blur' }).find('input[type="range"]').exists()).toBe(false)
  })

  it('explains that the speaker is found later when Follow the person is chosen', () => {
    expect(mountPanel({ mode: 'follow_person' }).text()).toContain('found while the clips are made')
  })

  it('hides the vertical modes for a vertical video and explains why', () => {
    const wrapper = mountPanel({ mode: 'original', verticalSource: true })
    expect(wrapper.findAll('.option-card')).toHaveLength(1)
    expect(wrapper.text()).toContain('already vertical')
  })
})
