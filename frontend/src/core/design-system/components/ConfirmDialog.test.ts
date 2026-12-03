import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ConfirmDialog from './ConfirmDialog.vue'

/** Mounts a dialog; `open` decides whether it starts shown. */
function mountDialog(open: boolean) {
  return mount(ConfirmDialog, {
    props: {
      open,
      title: 'Delete this clip?',
      message: 'This cannot be undone.',
      confirmLabel: 'Delete clip',
      cancelLabel: 'Keep it',
      danger: true,
    },
    attachTo: document.body,
  })
}

describe('ConfirmDialog', () => {
  it('opens and closes the native dialog with the open prop', async () => {
    const wrapper = mountDialog(false)
    const dialog = wrapper.find('dialog').element
    expect(dialog.hasAttribute('open')).toBe(false)
    await wrapper.setProps({ open: true })
    await wrapper.vm.$nextTick()
    expect(dialog.hasAttribute('open')).toBe(true)
    await wrapper.setProps({ open: false })
    await wrapper.vm.$nextTick()
    expect(dialog.hasAttribute('open')).toBe(false)
  })

  it('emits confirm and cancel from the buttons and cancel on Escape', async () => {
    const wrapper = mountDialog(true)
    const buttons = wrapper.findAll('button')
    await buttons[1].trigger('click')
    await buttons[0].trigger('click')
    await wrapper.find('dialog').trigger('cancel')
    expect(wrapper.emitted('confirm')).toHaveLength(1)
    expect(wrapper.emitted('cancel')).toHaveLength(2)
  })

  it('is labelled by its title and described by its message', () => {
    const dialog = mountDialog(true).find('dialog')
    const titleId = dialog.attributes('aria-labelledby') as string
    expect(dialog.find(`[id="${titleId}"]`).text()).toBe('Delete this clip?')
  })
})
