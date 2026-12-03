import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import VideoPlayerDialog from './VideoPlayerDialog.vue'

const props = { title: 'Clip 2', src: '/api/clip.mp4', closeLabel: 'Close' }

describe('VideoPlayerDialog', () => {
  it('plays the video while open and has a labelled close button', async () => {
    const wrapper = mount(VideoPlayerDialog, { props: { ...props, open: true } })
    expect(wrapper.find('video').attributes('src')).toBe('/api/clip.mp4')
    expect(wrapper.find('video').attributes('controls')).toBeDefined()
    expect(wrapper.find('h2').text()).toBe('Clip 2')
    await wrapper.find('button[aria-label="Close"]').trigger('click')
    expect(wrapper.emitted('close')).toHaveLength(1)
  })

  it('removes the video when closed, so nothing keeps playing', () => {
    const wrapper = mount(VideoPlayerDialog, { props: { ...props, open: false } })
    expect(wrapper.find('video').exists()).toBe(false)
  })

  it('asks to close on Escape and on a click outside', async () => {
    const wrapper = mount(VideoPlayerDialog, { props: { ...props, open: true } })
    await wrapper.find('dialog').trigger('cancel')
    await wrapper.find('dialog').trigger('click')
    expect(wrapper.emitted('close')).toHaveLength(2)
  })
})
