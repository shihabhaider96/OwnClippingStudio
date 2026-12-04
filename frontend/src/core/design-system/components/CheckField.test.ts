import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import CheckField from './CheckField.vue'

describe('CheckField', () => {
  it('is a labelled checkbox that reports the new value', async () => {
    const wrapper = mount(CheckField, { props: { modelValue: false, label: 'Use it' } })
    expect(wrapper.find('label').text()).toBe('Use it')
    await wrapper.find('input').setValue(true)
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual([true])
  })

  it('keeps a hidden name for screen readers and can be disabled', () => {
    const wrapper = mount(CheckField, {
      props: { modelValue: true, label: 'Use it', hideLabel: true, disabled: true },
    })
    expect(wrapper.find('.visually-hidden').text()).toBe('Use it')
    expect(wrapper.find('input').attributes('disabled')).toBeDefined()
  })
})
