import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createAppI18n } from '@/i18n'
import NumberStepper from './NumberStepper.vue'

/** Mounts a stepper for "clips" between 2 and 20. */
function mountStepper(modelValue: number, extra: Record<string, unknown> = {}) {
  return mount(NumberStepper, {
    props: { label: 'Clips', modelValue, min: 2, max: 20, ...extra },
    global: { plugins: [createAppI18n()] },
  })
}

describe('NumberStepper', () => {
  it('steps up and down with the buttons', async () => {
    const wrapper = mountStepper(5, { step: 5 })
    await wrapper.find('[aria-label="Increase Clips"]').trigger('click')
    await wrapper.find('[aria-label="Decrease Clips"]').trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([[10], [2]])
  })

  it('disables the minus button at the minimum and the plus button at the maximum', () => {
    expect(
      mountStepper(2).find('[aria-label="Decrease Clips"]').attributes('disabled'),
    ).toBeDefined()
    expect(
      mountStepper(20).find('[aria-label="Increase Clips"]').attributes('disabled'),
    ).toBeDefined()
  })

  it('clamps a typed number into the allowed range', async () => {
    const wrapper = mountStepper(5)
    const input = wrapper.find('input')
    await input.setValue('99')
    await input.trigger('blur')
    expect(wrapper.emitted('update:modelValue')).toEqual([[20]])
    expect(input.element.value).toBe('20')
  })

  it('reverts text that is not a whole number and emits nothing', async () => {
    const wrapper = mountStepper(5)
    const input = wrapper.find('input')
    await input.setValue('abc')
    await input.trigger('blur')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    expect(input.element.value).toBe('5')
  })

  it('changes the value with the arrow keys', async () => {
    const wrapper = mountStepper(5)
    await wrapper.find('input').trigger('keydown', { key: 'ArrowUp' })
    await wrapper.find('input').trigger('keydown', { key: 'ArrowDown' })
    expect(wrapper.emitted('update:modelValue')).toEqual([[6], [4]])
  })

  it('follows a value change from outside', async () => {
    const wrapper = mountStepper(5)
    await wrapper.setProps({ modelValue: 12 })
    expect(wrapper.find('input').element.value).toBe('12')
  })
})
