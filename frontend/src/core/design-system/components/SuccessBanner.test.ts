import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import SuccessBanner from './SuccessBanner.vue'

describe('SuccessBanner', () => {
  it('announces the title and the message politely', () => {
    const wrapper = mount(SuccessBanner, { props: { title: 'Ready!', message: 'Saved here' } })
    expect(wrapper.attributes('role')).toBe('status')
    expect(wrapper.find('h2').text()).toBe('Ready!')
    expect(wrapper.text()).toContain('Saved here')
  })

  it('works without a message', () => {
    const wrapper = mount(SuccessBanner, { props: { title: 'Ready!' } })
    expect(wrapper.find('.success-banner__message').exists()).toBe(false)
  })
})
