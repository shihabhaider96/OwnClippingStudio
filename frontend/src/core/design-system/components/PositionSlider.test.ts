import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import PositionSlider from './PositionSlider.vue'

/** Mounts the slider at `modelValue`. */
function mountSlider(modelValue = 50, extra: Record<string, unknown> = {}) {
  return mount(PositionSlider, {
    props: { label: 'Crop position', modelValue, startLabel: 'Left', endLabel: 'Right', ...extra },
  })
}

describe('PositionSlider', () => {
  it('is labelled and shows both ends', () => {
    const wrapper = mountSlider()
    expect(wrapper.find('label').text()).toBe('Crop position')
    expect(wrapper.find('label').attributes('for')).toBe(wrapper.find('input').attributes('id'))
    expect(wrapper.text()).toContain('Left')
    expect(wrapper.text()).toContain('Right')
  })

  it('emits the new number while the thumb moves', async () => {
    const wrapper = mountSlider()
    await wrapper.find('input').setValue('20')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual([20])
  })

  it('can be disabled and describes its value', () => {
    const wrapper = mountSlider(30, { disabled: true, valueText: '30 percent from the left' })
    expect(wrapper.find('input').attributes('disabled')).toBeDefined()
    expect(wrapper.find('input').attributes('aria-valuetext')).toBe('30 percent from the left')
  })
})
