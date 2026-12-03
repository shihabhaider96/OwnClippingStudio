import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ClipCard from './ClipCard.vue'

const base = { title: 'Clip 2', playLabel: 'Play clip 2', detail: '0:00:30 – 0:01:00 · 12 MB' }

describe('ClipCard', () => {
  it('plays when the picture is pressed and shows number, detail and actions', async () => {
    const wrapper = mount(ClipCard, {
      props: { ...base, durationSeconds: 30 },
      slots: { default: '<button class="x">Download</button>' },
    })
    expect(wrapper.find('h3').text()).toBe('Clip 2')
    expect(wrapper.text()).toContain('12 MB')
    expect(wrapper.text()).toContain('0:00:30')
    expect(wrapper.find('.x').exists()).toBe(true)
    const play = wrapper.find('button.clip-card__play')
    expect(play.attributes('aria-label')).toBe('Play clip 2')
    await play.trigger('click')
    expect(wrapper.emitted('play')).toHaveLength(1)
  })

  it.each(['failed', 'missing'] as const)('cannot be played when %s', (state) => {
    const wrapper = mount(ClipCard, { props: { ...base, state, statusLabel: 'Why' } })
    expect(wrapper.find('button.clip-card__play').exists()).toBe(false)
    expect(wrapper.text()).toContain('Why')
  })
})
