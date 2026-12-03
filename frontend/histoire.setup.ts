import { defineSetupVue3 } from '@histoire/plugin-vue'
import { createPinia } from 'pinia'
import { createMemoryHistory } from 'vue-router'
import '@/core/design-system/tokens.css'
import '@/core/design-system/base.css'
import { createAppI18n } from '@/i18n'
import { createAppRouter } from '@/router'

/**
 * Gives every story the same i18n instance and design tokens as the real app, plus Pinia and an
 * in-memory router so screens that use the step shell can be previewed.
 */
export const setupVue3 = defineSetupVue3(({ app }) => {
  app.use(createPinia())
  app.use(createAppI18n())
  app.use(createAppRouter(createMemoryHistory()))
})
