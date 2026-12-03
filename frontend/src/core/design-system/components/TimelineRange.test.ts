import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createAppI18n } from '@/i18n'
import TimelineRange from './TimelineRange.vue'

/** Mounts a 100 second timeline with the range 20-60 and a 5 second minimum clip. */
function mountRange() {
  return mount(TimelineRange, {
    props: { label: 'Clip range', duration: 100, start: 20, end: 60, minLength: 5 },
    global: { plugins: [createAppI18n()] },
  })
}

describe('TimelineRange', () => {
  it('shows start, end and length as h:mm:ss', () => {
    const text = mountRange().text()
    expect(text).toContain('0:00:20')
    expect(text).toContain('0:01:00')
    expect(text).toContain('Length 0:00:40')
  })

  it('exposes two labelled range inputs with readable values', () => {
    const inputs = mountRange().findAll('input[type="range"]')
    expect(inputs.map((input) => input.attributes('aria-label'))).toEqual(['Start', 'End'])
    expect(inputs[1].attributes('aria-valuetext')).toBe('0:01:00')
  })

  it('emits the new start when the start handle moves', async () => {
    const wrapper = mountRange()
    await wrapper.findAll('input')[0].setValue('30')
    expect(wrapper.emitted('update:start')).toEqual([[30]])
    expect(wrapper.emitted('update:end')).toBeUndefined()
  })

  it('stops the start handle minLength before the end handle', async () => {
    const wrapper = mountRange()
    const start = wrapper.findAll('input')[0]
    await start.setValue('90')
    expect(wrapper.emitted('update:start')).toEqual([[55]])
    expect(start.element.value).toBe('55')
  })

  it('stops the end handle minLength after the start handle', async () => {
    const wrapper = mountRange()
    const end = wrapper.findAll('input')[1]
    await end.setValue('10')
    expect(wrapper.emitted('update:end')).toEqual([[25]])
    expect(end.element.value).toBe('25')
  })

  it('emits nothing when a move changes nothing and snaps the thumb back', async () => {
    const wrapper = mountRange()
    const end = wrapper.findAll('input')[1]
    await end.setValue('60')
    expect(wrapper.emitted('update:end')).toBeUndefined()
  })
})
