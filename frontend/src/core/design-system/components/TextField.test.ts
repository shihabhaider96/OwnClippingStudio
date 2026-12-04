import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import TextField from './TextField.vue'

describe('TextField', () => {
  it('lets the text choose its direction, so Urdu is typed right to left', () => {
    const wrapper = mount(TextField, { props: { modelValue: '', label: 'Hook text' } })
    expect(wrapper.find('input').attributes('dir')).toBe('auto')
  })
})
