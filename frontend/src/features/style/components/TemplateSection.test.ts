import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import TemplateSection from './TemplateSection.vue'

const props = {
  title: 'Intro',
  description: 'The first seconds.',
  options: [
    { value: 'none', title: 'None', description: 'No intro.' },
    { value: 'hook_text', title: 'Hook text', description: 'Big text.' },
  ],
  selected: 'none',
}

describe('TemplateSection', () => {
  it('marks the chosen card and reports another choice', async () => {
    const wrapper = mount(TemplateSection, { props })
    const cards = wrapper.findAll('.option-card')
    expect(cards.map((card) => card.attributes('aria-pressed'))).toEqual(['true', 'false'])
    await cards[1].trigger('click')
    expect(wrapper.emitted('select')).toEqual([['hook_text']])
  })

  it('shows the text field of a template and reports typing', async () => {
    const text = {
      label: 'Hook text',
      value: '',
      placeholder: 'Wait',
      hint: '0 / 40',
      maxLength: 40,
    }
    const wrapper = mount(TemplateSection, { props: { ...props, selected: 'hook_text', text } })
    const input = wrapper.find('input')
    expect(input.attributes('maxlength')).toBe('40')
    await input.setValue('Hi')
    expect(wrapper.emitted('text')).toEqual([['Hi']])
  })
})
