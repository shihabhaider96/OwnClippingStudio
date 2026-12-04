import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createAppI18n } from '@/i18n'
import { fallbackFolders, sampleFolders, sampleGraphics } from '../storageFixtures'
import FoldersSection from './FoldersSection.vue'
import GraphicsSection from './GraphicsSection.vue'

const global = { plugins: [createAppI18n()] }

describe('FoldersSection', () => {
  it('shows both folders and asks to choose one', async () => {
    const wrapper = mount(FoldersSection, { props: { folders: sampleFolders }, global })
    expect(wrapper.text()).toContain('F:\\OwnClipping\\Clips')
    expect(wrapper.text()).toContain('F:\\OwnClipping\\Data')
    await wrapper.findAll('button')[1]!.trigger('click')
    expect(wrapper.emitted('choose')).toEqual([['work']])
  })

  it('says why another folder is used', () => {
    const wrapper = mount(FoldersSection, { props: { folders: fallbackFolders }, global })
    expect(wrapper.text()).toContain('drive was not found')
    expect(wrapper.text()).toContain('F:\\OwnClipping\\Clips')
  })

  it('shows the move and blocks choosing meanwhile', () => {
    const folders = {
      ...sampleFolders,
      move: { status: 'moving' as const, percent: 42, target: 'E:\\Work', error: null },
    }
    const wrapper = mount(FoldersSection, { props: { folders }, global })
    expect(wrapper.find('[role="progressbar"]').attributes('aria-valuenow')).toBe('42')
    expect(wrapper.findAll('button').every((button) => button.element.disabled)).toBe(true)
  })
})

describe('GraphicsSection', () => {
  it('shows the card, its free memory and the switch', async () => {
    const wrapper = mount(GraphicsSection, { props: { graphics: sampleGraphics }, global })
    expect(wrapper.text()).toContain('NVIDIA Quadro P1000')
    expect(wrapper.text()).toContain('3.4 GB')
    await wrapper.find('input[role="switch"]').setValue(false)
    expect(wrapper.emitted('use-gpu')).toEqual([[false]])
  })

  it('says why a part runs on the processor', () => {
    const graphics = {
      ...sampleGraphics,
      export: { available: false, reason: 'driver_too_old' as const },
    }
    const wrapper = mount(GraphicsSection, { props: { graphics }, global })
    expect(wrapper.text()).toContain('driver')
  })
})
