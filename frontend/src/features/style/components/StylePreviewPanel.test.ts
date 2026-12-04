import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createAppI18n } from '@/i18n'
import StylePreviewPanel from './StylePreviewPanel.vue'

const base = {
  part: 'intro' as const,
  src: null,
  phase: 'idle' as const,
  hasTemplate: true,
  vertical: true,
  follows: false,
}

/** Mounts the panel with the app texts. */
function render(props: Partial<InstanceType<typeof StylePreviewPanel>['$props']>) {
  return mount(StylePreviewPanel, {
    props: { ...base, ...props },
    global: { plugins: [createAppI18n()] },
  })
}

describe('StylePreviewPanel', () => {
  it('invites to pick a template when there is none', () => {
    const wrapper = render({ hasTemplate: false })
    expect(wrapper.text()).toContain('Pick an intro, an outro or captions')
    expect(wrapper.find('video').exists()).toBe(false)
  })

  it('offers the caption preview only while captions are on', () => {
    expect(render({}).findAll('[role="radio"]')).toHaveLength(2)
    expect(render({ captions: true }).findAll('[role="radio"]')).toHaveLength(3)
  })

  it('keeps the last video visible while the next one is made', () => {
    const wrapper = render({ src: '/api/style/preview/p1/file', phase: 'preparing' })
    expect(wrapper.find('video').attributes('src')).toBe('/api/style/preview/p1/file')
    expect(wrapper.text()).toContain('Preparing preview…')
  })

  it('says when it waits for a running job', () => {
    expect(render({ phase: 'waiting' }).text()).toContain('Waiting for the running job')
  })

  it('offers to try again after a failure', async () => {
    const wrapper = render({ phase: 'failed' })
    expect(wrapper.find('[role="alert"]').text()).toContain('could not be made')
    await wrapper.find('.text-button').trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
  })

  it('switches between intro and outro', async () => {
    const wrapper = render({})
    const outro = wrapper.findAll('[role="radio"]').find((item) => item.text() === 'Outro')
    await outro?.trigger('click')
    expect(wrapper.emitted('part')).toEqual([['outro']])
  })
})
