import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createAppI18n } from '@/i18n'
import OutputFramePreview from './OutputFramePreview.vue'

/** Mounts the preview. */
function mountPreview(props: Record<string, unknown> = {}) {
  return mount(OutputFramePreview, {
    props: {
      src: '/api/preview/frame?x=1',
      alt: 'Still',
      timeLabel: '0:00:10',
      vertical: true,
      ...props,
    },
    global: { plugins: [createAppI18n()] },
  })
}

describe('OutputFramePreview', () => {
  it('shows a loading state until the picture arrives, then the picture and its time', async () => {
    const wrapper = mountPreview()
    expect(wrapper.find('[role="status"]').text()).toContain('Loading picture')
    await wrapper.find('img').trigger('load')
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    expect(wrapper.find('img').attributes('alt')).toBe('Still')
    expect(wrapper.text()).toContain('Taken at 0:00:10')
  })

  it('says the picture failed but clips still work', async () => {
    const wrapper = mountPreview()
    await wrapper.find('img').trigger('error')
    expect(wrapper.text()).toContain('Your clips will still work.')
  })

  it('loads again when the address changes', async () => {
    const wrapper = mountPreview()
    await wrapper.find('img').trigger('load')
    await wrapper.setProps({ src: '/api/preview/frame?x=2' })
    expect(wrapper.find('[role="status"]').exists()).toBe(true)
  })

  it('uses the 9:16 box only for vertical modes', () => {
    expect(mountPreview().find('.frame-preview__stage--vertical').exists()).toBe(true)
    expect(mountPreview({ vertical: false }).find('.frame-preview__stage--vertical').exists()).toBe(
      false,
    )
  })
})
