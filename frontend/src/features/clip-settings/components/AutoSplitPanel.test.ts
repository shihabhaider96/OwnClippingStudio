import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createAppI18n } from '@/i18n'
import AutoSplitPanel from './AutoSplitPanel.vue'

const props = {
  totalSeconds: 3600,
  lengthSeconds: 30,
  customLength: false,
  lengthChips: [15, 30, 45, 60, 90],
  clipCount: 5,
  countChips: [2, 5, 10, 15, 20],
  maxClips: 100,
  startFrom: 0,
}

/** Mounts the panel with `extra` props on top of a one-hour video. */
function mountPanel(extra: Record<string, unknown> = {}) {
  return mount(AutoSplitPanel, {
    props: { ...props, ...extra },
    global: { plugins: [createAppI18n()] },
  })
}

describe('AutoSplitPanel', () => {
  it('offers the presets and Custom, with 30s chosen', () => {
    const chips = mountPanel().findAll('[role="radiogroup"]')[0].findAll('[role="radio"]')
    expect(chips.map((chip) => chip.text())).toEqual(['15s', '30s', '45s', '60s', '90s', 'Custom'])
    expect(chips[1].attributes('aria-checked')).toBe('true')
  })

  it('hides presets the parent hides', () => {
    const chips = mountPanel({ lengthChips: [15] }).findAll('[role="radiogroup"]')[0]
    expect(chips.findAll('[role="radio"]').map((chip) => chip.text())).toEqual(['15s', 'Custom'])
  })

  it('reports a chosen length and Custom', async () => {
    const wrapper = mountPanel()
    const chips = wrapper.findAll('[role="radiogroup"]')[0].findAll('[role="radio"]')
    await chips[3].trigger('click')
    await chips[5].trigger('click')
    expect(wrapper.emitted('choose-length')).toEqual([[60], ['custom']])
  })

  it('shows the h:mm:ss field only for a custom length', async () => {
    const wrapper = mountPanel()
    expect(wrapper.text()).not.toContain('Custom length')
    const custom = mountPanel({ customLength: true, lengthSeconds: 37 })
    expect(custom.text()).toContain('Custom length')
    const input = custom.findAll('input').find((field) => field.element.value === '0:00:37')
    expect(input).toBeDefined()
    await input?.setValue('0:00:40')
    await input?.trigger('blur')
    expect(custom.emitted('custom-length')?.[0]).toEqual([40])
  })

  it('offers counts, a stepper and "Use all (X)"', async () => {
    const wrapper = mountPanel({ maxClips: 7, countChips: [2, 5] })
    const counts = wrapper.findAll('[role="radiogroup"]')[1].findAll('[role="radio"]')
    expect(counts.map((chip) => chip.text())).toEqual(['2', '5'])
    await counts[0].trigger('click')
    expect(wrapper.emitted('count')?.[0]).toEqual([2])
    const useAll = wrapper.findAll('button').find((button) => button.text() === 'Use all (7)')
    await useAll?.trigger('click')
    expect(wrapper.emitted('use-all')).toHaveLength(1)
  })

  it('disables "Use all" when every clip is already chosen and says when 100 is the limit', () => {
    const wrapper = mountPanel({ clipCount: 100, maxClips: 100 })
    const useAll = wrapper.findAll('button').find((button) => button.text() === 'Use all (100)')
    expect(useAll?.attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('At most 100 clips are possible.')
  })

  it('keeps "Start from" under Advanced', () => {
    const wrapper = mountPanel()
    const details = wrapper.find('details')
    expect(details.find('summary').text()).toBe('Advanced')
    expect(details.text()).toContain('Start from')
    expect(details.attributes('open')).toBeUndefined()
  })
})
