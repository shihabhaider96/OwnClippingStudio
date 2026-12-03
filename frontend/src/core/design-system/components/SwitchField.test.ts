import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import SwitchField from './SwitchField.vue'

describe('SwitchField', () => {
  it('is a labelled switch with its hint as description', () => {
    const wrapper = mount(SwitchField, {
      props: { modelValue: false, label: 'Keep videos', hint: 'Saves space' },
    })
    const input = wrapper.find('input')
    expect(input.attributes('role')).toBe('switch')
    expect(wrapper.find('label').text()).toContain('Keep videos')
    expect(wrapper.find(`#${input.attributes('aria-describedby')}`).text()).toBe('Saves space')
  })

  it('reports the new value when toggled', async () => {
    const wrapper = mount(SwitchField, { props: { modelValue: false, label: 'Keep videos' } })
    await wrapper.find('input').setValue(true)
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual([true])
  })

  it('cannot be toggled when disabled', () => {
    const wrapper = mount(SwitchField, {
      props: { modelValue: true, label: 'Keep videos', disabled: true },
    })
    expect(wrapper.find('input').attributes('disabled')).toBeDefined()
    expect(wrapper.find('input').element.checked).toBe(true)
  })
})
