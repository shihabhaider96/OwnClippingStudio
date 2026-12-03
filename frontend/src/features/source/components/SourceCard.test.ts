import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { SourceInfo } from '@/core/api/sourceClient'
import { createAppI18n } from '@/i18n'
import SourceCard from './SourceCard.vue'

const link: SourceInfo = {
  id: 'a1',
  kind: 'link',
  title: 'Talk',
  channel: 'Chan',
  durationSeconds: 3600,
  thumbnailUrl: 'https://img/x.jpg',
  liveStatus: 'not_live',
  isClippable: true,
  url: 'https://a.com/v',
  youtubeVideoId: null,
  extractor: 'Generic',
  availableHeights: [],
  width: 1920,
  height: 1080,
  isVertical: false,
  fileName: null,
  fileSizeBytes: null,
  folder: null,
  filePath: null,
}

const file: SourceInfo = {
  ...link,
  id: 'f1',
  kind: 'file',
  title: 'holiday',
  channel: null,
  thumbnailUrl: '/api/source/file/thumbnail?v=f1',
  fileName: 'holiday.mp4',
  fileSizeBytes: 1_572_864_000,
  folder: 'D:\\Videos\\Family',
  filePath: 'D:\\Videos\\Family\\holiday.mp4',
}

/** Mounts the card with the app's texts. */
function mountCard(source: SourceInfo) {
  return mount(SourceCard, { props: { source }, global: { plugins: [createAppI18n()] } })
}

describe('SourceCard', () => {
  it('shows the file name with extension, resolution, size, folder and the full path as tooltip', () => {
    const wrapper = mountCard(file)
    expect(wrapper.find('h2').text()).toBe('holiday.mp4')
    expect(wrapper.text()).toContain('Resolution 1920×1080')
    expect(wrapper.text()).toContain('Size 1.5 GB')
    expect(wrapper.text()).toContain('Folder D:\\Videos\\Family')
    expect(wrapper.find('.source-card__folder').attributes('title')).toBe(
      'D:\\Videos\\Family\\holiday.mp4',
    )
    expect(wrapper.find('h2').attributes('title')).toBe('D:\\Videos\\Family\\holiday.mp4')
  })

  it('shows the picture of the file like a link thumbnail', () => {
    expect(mountCard(file).find('img').attributes('src')).toBe('/api/source/file/thumbnail?v=f1')
  })

  it('keeps the link card as before: title and channel, no file details', () => {
    const wrapper = mountCard(link)
    expect(wrapper.find('h2').text()).toBe('Talk')
    expect(wrapper.text()).toContain('By Chan')
    expect(wrapper.text()).not.toContain('Resolution')
    expect(wrapper.text()).not.toContain('Folder')
  })

  it('leaves out what is not known', () => {
    const wrapper = mountCard({ ...file, width: null, height: null, fileSizeBytes: null })
    expect(wrapper.text()).not.toContain('Resolution')
    expect(wrapper.text()).not.toContain('Size')
  })

  it('asks to choose another video', async () => {
    const wrapper = mountCard(file)
    await wrapper.find('.text-button').trigger('click')
    expect(wrapper.emitted('change')).toHaveLength(1)
  })
})
