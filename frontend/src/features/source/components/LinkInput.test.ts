import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createAppI18n } from '@/i18n'
import LinkInput from './LinkInput.vue'

/** Mounts the input with a starting text; like a real v-model, it feeds updates back in. */
function mountInput(modelValue = '') {
  const wrapper = mount(LinkInput, {
    props: {
      modelValue,
      'onUpdate:modelValue': (value: string) => wrapper.setProps({ modelValue: value }),
    },
    global: { plugins: [createAppI18n()] },
  })
  return wrapper
}

describe('LinkInput', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('submits the trimmed text on Enter, once', async () => {
    const wrapper = mountInput('  https://a.com/v  ')
    const input = wrapper.find('input')
    await input.trigger('keydown', { key: 'Enter' })
    await input.trigger('blur')
    expect(wrapper.emitted('submit')).toEqual([['https://a.com/v']])
  })

  it('does not submit empty text', async () => {
    const wrapper = mountInput('   ')
    await wrapper.find('input').trigger('blur')
    expect(wrapper.emitted('submit')).toBeUndefined()
  })

  it('pastes from the clipboard and submits at once', async () => {
    vi.stubGlobal('navigator', {
      clipboard: { readText: () => Promise.resolve(' https://a.com/p ') },
    })
    const wrapper = mountInput()
    await wrapper.find('button').trigger('click')
    await flushPromises()
    expect(wrapper.emitted('update:modelValue')).toEqual([['https://a.com/p']])
    expect(wrapper.emitted('submit')).toEqual([['https://a.com/p']])
  })

  it('explains Ctrl+V when the clipboard is blocked', async () => {
    vi.stubGlobal('navigator', { clipboard: { readText: () => Promise.reject(new Error('no')) } })
    const wrapper = mountInput()
    await wrapper.find('button').trigger('click')
    await flushPromises()
    expect(wrapper.emitted('submit')).toBeUndefined()
    expect(wrapper.text()).toContain('Ctrl+V')
  })
})
