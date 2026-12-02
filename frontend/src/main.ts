import { createPinia } from 'pinia'
import { createApp } from 'vue'
import '@/core/design-system/tokens.css'
import '@/core/design-system/base.css'
import App from './App.vue'
import { createAppI18n } from './i18n'
import { createAppRouter } from './router'

createApp(App).use(createPinia()).use(createAppI18n()).use(createAppRouter()).mount('#app')
