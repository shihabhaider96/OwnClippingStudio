import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory } from 'vue-router'
import { describe, expect, it, vi } from 'vitest'
import App from './App.vue'
import * as client from './core/api/client'
import { createAppI18n } from './i18n'
import { createAppRouter } from './router'

/** Mounts the whole app on a given path with the backend mocked as healthy. */
async function mountAt(path: string) {
  vi.spyOn(client, 'fetchHealth').mockResolvedValue({ status: 'ok', tools: {} })
  const router = createAppRouter(createMemoryHistory())
  await router.push(path)
  const wrapper = mount(App, { global: { plugins: [createPinia(), createAppI18n(), router] } })
  await flushPromises()
  return { wrapper, router }
}

describe('App', () => {
  it('shows the first step with the permission note and no Back button', async () => {
    const { wrapper } = await mountAt('/')
    expect(wrapper.text()).toContain('Only use videos you own or have permission to use.')
    expect(wrapper.find('.secondary-button').exists()).toBe(false)
    expect(wrapper.find('[aria-current="step"]').text()).toContain('Source')
  })

  it('walks through all four steps with the single primary button', async () => {
    const { wrapper, router } = await mountAt('/source')
    for (const expected of ['/clips', '/style', '/results']) {
      await wrapper.find('.primary-button').trigger('click')
      await flushPromises()
      expect(router.currentRoute.value.path).toBe(expected)
    }
    expect(wrapper.find('.primary-button').text()).toBe('Start over')
    await wrapper.find('.primary-button').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/source')
  })
})
