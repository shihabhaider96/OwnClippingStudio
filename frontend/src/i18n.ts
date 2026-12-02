import { createI18n } from 'vue-i18n'
import en from '@/locales/en.json'

/** Message shape is derived from en.json so a missing key is a compile-time error. */
export type MessageSchema = typeof en

/**
 * Creates the app's i18n instance. A factory (not a singleton) so tests and Histoire stories
 * each get a fresh instance.
 */
export function createAppI18n() {
  return createI18n<[MessageSchema], 'en'>({
    legacy: false,
    locale: 'en',
    fallbackLocale: 'en',
    messages: { en },
  })
}
