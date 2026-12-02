import { HstVue } from '@histoire/plugin-vue'
import { defineConfig } from 'histoire'

export default defineConfig({
  plugins: [HstVue()],
  setupFile: '/histoire.setup.ts',
  theme: { title: 'OwnClipping Studio', darkClass: 'dark' },
})
