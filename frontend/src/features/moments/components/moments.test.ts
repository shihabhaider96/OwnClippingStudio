import { mount, type VueWrapper } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createAppI18n } from '@/i18n'
import {
  foundData,
  possibleMoment,
  searchingData,
  storyMoment,
  storySentences,
  unsearched,
} from '../momentFixtures'
import MomentAdjuster from './MomentAdjuster.vue'
import MomentHooksSection from './MomentHooksSection.vue'
import MomentList from './MomentList.vue'
import MomentSearchPanel from './MomentSearchPanel.vue'

const global = { plugins: [createAppI18n()] }

/** The button with this text. */
function button(wrapper: VueWrapper, text: string) {
  const found = wrapper.findAll('button').find((item) => item.text() === text)
  if (!found) throw new Error(`No button "${text}"`)
  return found
}

describe('MomentSearchPanel', () => {
  /** The panel with these moments and this language. */
  const panel = (data: typeof unsearched, language: 'auto' | 'ur' = 'auto') =>
    mount(MomentSearchPanel, { props: { data, language, quality: 'fast' }, global })

  it('says what a search costs and starts one', async () => {
    const wrapper = panel(unsearched)
    expect(wrapper.text()).toContain('Takes about 25 minutes')
    expect(wrapper.text()).toContain('about 2.6 GB is downloaded once')
    expect(wrapper.text()).toContain('Close Chrome tabs, Discord and games for best speed.')
    await button(wrapper, 'Find moments').trigger('click')
    expect(wrapper.emitted('find')).toHaveLength(1)
  })

  it('recommends the better model for Urdu', () => {
    expect(panel(unsearched, 'ur').text()).toContain('Better is recommended for Urdu and Hindi.')
    expect(panel(unsearched).text()).not.toContain('Better is recommended')
  })

  it('shows the progress with a way to stop', async () => {
    const wrapper = panel(searchingData)
    expect(wrapper.text()).toContain('Listening to the video…')
    expect(wrapper.find('[role="progressbar"]').attributes('aria-valuenow')).toBe('32')
    await button(wrapper, 'Stop').trigger('click')
    expect(wrapper.emitted('cancel')).toHaveLength(1)
  })

  it('explains a failure', () => {
    const wrapper = panel({ ...unsearched, status: 'failed', error: 'model_failed' })
    expect(wrapper.find('[role="alert"]').text()).toContain('The language model could not run')
  })
})

describe('MomentList', () => {
  /** A list of the two example moments. */
  const list = () =>
    mount(MomentList, {
      props: {
        moments: foundData.moments,
        categories: ['story', 'tip'],
        filter: 'all',
        total: 2,
        selected: 1,
        videoSeconds: 3600,
        sentences: storySentences,
      },
      global,
    })

  it('shows every fact of a moment, plays it on click and ticks it', async () => {
    const wrapper = list()
    const card = wrapper.find('.moment-card')
    for (const text of ['The day the shop almost closed', 'Story', '0:01:02 – 0:01:44']) {
      expect(card.text()).toContain(text)
    }
    expect(card.text()).toContain('Score 86')
    expect(card.text()).toContain('We had four days left')
    await card.find('.moment-card__play').trigger('click')
    expect(wrapper.emitted('play')?.[0]?.[0]).toMatchObject({ startMs: 62_000 })
    await card.find('input[type="checkbox"]').setValue(false)
    expect(wrapper.emitted('toggle')?.[0]).toEqual(['m1', false])
  })

  it('offers the categories that occur and select all or none', async () => {
    const wrapper = list()
    expect(wrapper.findAll('[role="radio"]').map((r) => r.text())).toEqual(['All', 'Story', 'Tip'])
    await button(wrapper, 'Select none').trigger('click')
    expect(wrapper.emitted('selectAll')?.[0]).toEqual([false])
  })

  it('adjusts a moment', async () => {
    const wrapper = list()
    await button(wrapper, 'Adjust').trigger('click')
    expect(wrapper.emitted('needSentences')).toHaveLength(1)
    await button(wrapper, 'Apply').trigger('click')
    expect(wrapper.emitted('apply')?.[0]).toEqual(['m1', 4, 8])
  })
})

describe('MomentAdjuster', () => {
  it('moves the handles from sentence to sentence', async () => {
    const wrapper = mount(MomentAdjuster, {
      props: { sentences: storySentences, first: 10, last: 12 },
      global,
    })
    const [start, end] = wrapper.findAll('input[type="range"]')
    await start?.setValue(9)
    await end?.setValue(14)
    expect(wrapper.text()).toContain('This is sentence number 12.')
    await button(wrapper, 'Play this range').trigger('click')
    expect(wrapper.emitted('play')?.[0]?.[0]).toEqual({ startMs: 110_000, endMs: 158_000 })
    await button(wrapper, 'Apply').trigger('click')
    expect(wrapper.emitted('apply')?.[0]).toEqual([11, 15])
  })
})

describe('MomentHooksSection', () => {
  it('sends a changed hook when its field is left', async () => {
    const wrapper = mount(MomentHooksSection, {
      props: { aiHook: true, coldOpen: false, hooks: [storyMoment] },
      global,
    })
    const field = wrapper.find('input[dir="auto"]')
    await field.setValue('New line')
    expect(wrapper.emitted('hook')).toBeUndefined()
    await field.trigger('blur')
    expect(wrapper.emitted('hook')?.[0]).toEqual(['m1', 'New line'])
    await wrapper.findAll('input[role="switch"]')[1]?.setValue(true)
    expect(wrapper.emitted('coldOpen')?.[0]).toEqual([true])
  })

  it('hides the lines while AI hook text is off', () => {
    const wrapper = mount(MomentHooksSection, {
      props: { aiHook: false, coldOpen: false, hooks: [storyMoment] },
      global,
    })
    expect(wrapper.find('input[dir="auto"]').exists()).toBe(false)
  })
})

describe('lower confidence moments and Search again', () => {
  const listProps = {
    categories: ['tip' as const, 'story' as const],
    filter: 'all' as const,
    total: 1,
    selected: 0,
    videoSeconds: 3600,
    sentences: [],
  }

  it('lists possible moments in their own group under the strong ones', () => {
    const wrapper = mount(MomentList, {
      props: { ...listProps, moments: [storyMoment, possibleMoment] },
      global,
    })
    expect(wrapper.text()).toContain('Possible moments (lower confidence)')
    expect(wrapper.findAll('.moment-list__cards')).toHaveLength(2)
    expect(wrapper.find('.moment-list__possible').text()).toContain('A calm point about patience')
  })

  it('has no group when every moment is strong, and "Show more" reports its switch', async () => {
    const wrapper = mount(MomentList, {
      props: { ...listProps, moments: [storyMoment] },
      global,
    })
    expect(wrapper.text()).not.toContain('Possible moments')
    await wrapper.find('input[role="switch"]').setValue(true)
    expect(wrapper.emitted('showMore')).toEqual([[true]])
  })

  it('asks for new moments with "Search again" once a search is done', async () => {
    const wrapper = mount(MomentSearchPanel, {
      props: { data: foundData, language: 'auto', quality: 'fast' },
      global,
    })
    await button(wrapper, 'Search again').trigger('click')
    expect(wrapper.emitted('again')).toHaveLength(1)
    expect(wrapper.emitted('find')).toBeUndefined()
  })

  it('hints at Urdu when Auto heard Hindi', () => {
    const heard = { ...unsearched, spoken: 'hi' }
    const hint = 'Is this Urdu? Choose Urdu for Urdu script.'
    const auto = mount(MomentSearchPanel, {
      props: { data: heard, language: 'auto', quality: 'fast' },
      global,
    })
    expect(auto.text()).toContain(hint)
    const chosen = mount(MomentSearchPanel, {
      props: { data: heard, language: 'hi', quality: 'fast' },
      global,
    })
    expect(chosen.text()).not.toContain(hint)
  })
})
