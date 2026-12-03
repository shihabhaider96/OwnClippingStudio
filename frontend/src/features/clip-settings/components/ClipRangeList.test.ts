import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createAppI18n } from '@/i18n'
import ClipRangeList from './ClipRangeList.vue'

/** `count` clips of 30 seconds. */
function clips(count: number) {
  return Array.from({ length: count }, (_, i) => ({ start: i * 30, end: i * 30 + 30 }))
}

/** Mounts the list. */
function mountList(props: Record<string, unknown>) {
  return mount(ClipRangeList, { props: props as never, global: { plugins: [createAppI18n()] } })
}

describe('ClipRangeList', () => {
  it('lists each clip as "Clip 1: 00:00 – 00:30"', () => {
    const items = mountList({ clips: clips(2), videoSeconds: 600 }).findAll('li')
    expect(items.map((item) => item.text())).toEqual([
      'Clip 1: 00:00 – 00:30',
      'Clip 2: 00:30 – 01:00',
    ])
  })

  it('shows the first 6 and "N more clips"', () => {
    const wrapper = mountList({ clips: clips(9), videoSeconds: 600 })
    expect(wrapper.findAll('li')).toHaveLength(6)
    expect(wrapper.text()).toContain('3 more clips')
  })

  it('says "1 more clip" in the singular and nothing for exactly 6', () => {
    expect(mountList({ clips: clips(7), videoSeconds: 600 }).text()).toContain('1 more clip')
    expect(mountList({ clips: clips(6), videoSeconds: 600 }).text()).not.toContain('more')
  })

  it('writes hours for a long video', () => {
    const item = mountList({ clips: clips(1), videoSeconds: 7200 }).find('li')
    expect(item.text()).toBe('Clip 1: 0:00:00 – 0:00:30')
  })

  it('warns when the last clip is shorter', () => {
    const wrapper = mountList({ clips: clips(2), videoSeconds: 600, shortLastSeconds: 10 })
    expect(wrapper.find('[role="note"]').text()).toContain('only 0:00:10 long')
    expect(
      mountList({ clips: clips(2), videoSeconds: 600 })
        .find('[role="note"]')
        .exists(),
    ).toBe(false)
  })
})
