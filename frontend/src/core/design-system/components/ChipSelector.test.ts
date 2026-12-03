import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ChipSelector from './ChipSelector.vue'

const options = [
  { value: 15, label: '15s' },
  { value: 30, label: '30s' },
  { value: 45, label: '45s', disabled: true },
  { value: 60, label: '60s' },
]

/** Mounts a selector with 30 chosen. */
function mountSelector(extra: Record<string, unknown> = {}) {
  return mount(ChipSelector, {
    props: { label: 'Clip length', options, modelValue: 30, ...extra },
    attachTo: document.body,
  })
}

describe('ChipSelector', () => {
  it('marks only the chosen chip and keeps only it in the tab order', () => {
    const chips = mountSelector().findAll('[role="radio"]')
    expect(chips.map((chip) => chip.attributes('aria-checked'))).toEqual([
      'false',
      'true',
      'false',
      'false',
    ])
    expect(chips.map((chip) => chip.attributes('tabindex'))).toEqual(['-1', '0', '-1', '-1'])
  })

  it('emits the value of a clicked chip', async () => {
    const wrapper = mountSelector()
    await wrapper.findAll('[role="radio"]')[3].trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([[60]])
  })

  it('chooses the next enabled chip with the arrow key and skips the disabled one', async () => {
    const wrapper = mountSelector()
    await wrapper.findAll('[role="radio"]')[1].trigger('keydown', { key: 'ArrowRight' })
    expect(wrapper.emitted('update:modelValue')).toEqual([[60]])
  })

  it('does not emit for disabled chips or when the whole group is disabled', async () => {
    const wrapper = mountSelector({ disabled: true })
    await wrapper.findAll('[role="radio"]')[0].trigger('click')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
  })

  it('falls back to the first enabled chip for the tab stop when nothing is chosen', () => {
    const chips = mountSelector({ modelValue: undefined }).findAll('[role="radio"]')
    expect(chips[0].attributes('tabindex')).toBe('0')
  })
})
