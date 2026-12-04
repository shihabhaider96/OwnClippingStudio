import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import JobHistoryList from './JobHistoryList.vue'

const items = [
  { id: 'b', title: 'Second', detail: 'today', openLabel: 'Open clips of Second' },
  { id: 'a', title: 'First', detail: 'yesterday', openLabel: 'Open clips of First' },
]

describe('JobHistoryList', () => {
  it('marks the shown job and opens another one', async () => {
    const wrapper = mount(JobHistoryList, {
      props: { items, currentId: 'b', openText: 'Open clips', shownText: 'Shown' },
    })
    expect(wrapper.find('[aria-current="true"]').text()).toBe('Shown')
    const buttons = wrapper.findAll('button')
    expect(buttons).toHaveLength(1)
    expect(buttons[0].attributes('aria-label')).toBe('Open clips of First')
    await buttons[0].trigger('click')
    expect(wrapper.emitted('open')).toEqual([['a']])
  })
})
