import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createAppI18n } from '@/i18n'
import TimeInput from './TimeInput.vue'

/** Mounts a time input at 1:30 for a one-hour video. */
function mountInput(extra: Record<string, unknown> = {}) {
  return mount(TimeInput, {
    props: { label: 'Start', modelValue: 90, max: 3600, ...extra },
    global: { plugins: [createAppI18n()] },
  })
}

describe('TimeInput', () => {
  it('shows the value as h:mm:ss', () => {
    expect(mountInput().find('input').element.value).toBe('0:01:30')
  })

  it('emits seconds and normalizes the text on blur', async () => {
    const wrapper = mountInput()
    const input = wrapper.find('input')
    await input.setValue('2:05')
    await input.trigger('blur')
    expect(wrapper.emitted('update:modelValue')).toEqual([[125]])
    expect(input.element.value).toBe('0:02:05')
  })

  it('commits on Enter', async () => {
    const wrapper = mountInput()
    await wrapper.find('input').setValue('45')
    await wrapper.find('input').trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('update:modelValue')).toEqual([[45]])
  })

  it('shows a format error and emits nothing for invalid text', async () => {
    const wrapper = mountInput()
    await wrapper.find('input').setValue('1:75')
    await wrapper.find('input').trigger('blur')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    expect(wrapper.find('input').attributes('aria-invalid')).toBe('true')
    expect(wrapper.text()).toContain('h:mm:ss')
  })

  it('refuses a time past the maximum and names the limit', async () => {
    const wrapper = mountInput()
    await wrapper.find('input').setValue('2:00:00')
    await wrapper.find('input').trigger('blur')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    expect(wrapper.text()).toContain('1:00:00')
  })

  it('clears the error and follows a value change from outside', async () => {
    const wrapper = mountInput()
    await wrapper.find('input').setValue('oops')
    await wrapper.find('input').trigger('blur')
    await wrapper.setProps({ modelValue: 120 })
    expect(wrapper.find('input').element.value).toBe('0:02:00')
    expect(wrapper.find('input').attributes('aria-invalid')).toBeUndefined()
  })

  it('shows an error given by the parent', () => {
    const wrapper = mountInput({ error: 'End must be after start.' })
    expect(wrapper.text()).toContain('End must be after start.')
  })
})
