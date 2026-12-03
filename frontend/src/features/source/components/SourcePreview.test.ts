import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import type { SourceInfo } from '@/core/api/sourceClient'
import { createAppI18n } from '@/i18n'
import SourcePreview from './SourcePreview.vue'

const base: SourceInfo = {
  id: 'a1',
  kind: 'link',
  title: 'Zoo',
  channel: null,
  durationSeconds: 19,
  thumbnailUrl: null,
  liveStatus: 'not_live',
  isClippable: true,
  url: 'https://www.youtube.com/watch?v=jNQXAC9IVRw',
  youtubeVideoId: 'jNQXAC9IVRw',
  extractor: 'Youtube',
  availableHeights: [],
  width: 1920,
  height: 1080,
  isVertical: false,
  fileName: null,
  fileSizeBytes: null,
  folder: null,
  filePath: null,
}

/** Mounts the preview for a source. */
function mountPreview(source: SourceInfo | null) {
  return mount(SourcePreview, {
    props: { source },
    global: { plugins: [createAppI18n()] },
    attachTo: document.body,
  })
}

describe('SourcePreview', () => {
  it('embeds the official YouTube player for YouTube links', () => {
    const frame = mountPreview(base).find('iframe')
    expect(frame.attributes('src')).toBe(
      'https://www.youtube-nocookie.com/embed/jNQXAC9IVRw?enablejsapi=1',
    )
    expect(frame.attributes('title')).toContain('Zoo')
  })

  it('plays a local file from the backend', () => {
    const video = mountPreview({ ...base, kind: 'file', youtubeVideoId: null, url: null }).find(
      'video',
    )
    expect(video.attributes('src')).toBe('/api/source/file?v=a1')
    expect(video.attributes('controls')).toBeDefined()
  })

  it('shows only a thumbnail and a note for other sites', () => {
    const wrapper = mountPreview({ ...base, youtubeVideoId: null })
    expect(wrapper.find('iframe').exists()).toBe(false)
    expect(wrapper.find('video').exists()).toBe(false)
    expect(wrapper.text()).toContain('preview player is not available')
  })

  it('shows an empty state before a video is chosen', () => {
    const wrapper = mountPreview(null)
    expect(wrapper.find('iframe').exists()).toBe(false)
    expect(wrapper.text()).toContain('Preview')
  })

  it('moves a local video to the requested second', async () => {
    const wrapper = mountPreview({ ...base, kind: 'file', youtubeVideoId: null, url: null })
    await wrapper.setProps({ seek: { seconds: 42, token: 1 } })
    expect((wrapper.find('video').element as HTMLVideoElement).currentTime).toBe(42)
    wrapper.unmount()
  })

  it('tells the YouTube player to seek with a message', async () => {
    const wrapper = mountPreview(base)
    const target = (wrapper.find('iframe').element as HTMLIFrameElement).contentWindow
    const post = vi.fn()
    if (target) target.postMessage = post
    await wrapper.setProps({ seek: { seconds: 90, token: 1 } })
    await nextTick()
    expect(post).toHaveBeenCalledOnce()
    expect(JSON.parse(post.mock.calls[0][0])).toEqual({
      event: 'command',
      func: 'seekTo',
      args: [90, true],
    })
    wrapper.unmount()
  })
})
