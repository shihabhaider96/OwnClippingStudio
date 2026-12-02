import { defineSetupVue3 } from '@histoire/plugin-vue'
import '@/core/design-system/tokens.css'
import '@/core/design-system/base.css'
import { createAppI18n } from '@/i18n'

/** Gives every story the same i18n instance and design tokens as the real app. */
export const setupVue3 = defineSetupVue3(({ app }) => {
  app.use(createAppI18n())
})
