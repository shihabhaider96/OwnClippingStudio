import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

/** What the person chose: follow the operating system, or force one theme. */
export type ThemePreference = 'system' | 'light' | 'dark'

/** localStorage key of the saved preference. */
export const THEME_STORAGE_KEY = 'ownclipping.theme'

const DARK_QUERY = '(prefers-color-scheme: dark)'

/** Type guard so a corrupted saved value falls back to following the system. */
function isPreference(value: unknown): value is ThemePreference {
  return value === 'system' || value === 'light' || value === 'dark'
}

/**
 * Theme state (single source of truth). Default is "follow the system"; the toggle switches to
 * the opposite of what is showing and remembers it. The theme is applied as a `light`/`dark`
 * class on `<html>`, which `tokens.css` reads.
 */
export const useThemeStore = defineStore('theme', () => {
  const preference = ref<ThemePreference>('system')
  const systemDark = ref(false)

  const isDark = computed(() =>
    preference.value === 'system' ? systemDark.value : preference.value === 'dark',
  )

  /** Puts the class for an explicit preference on `<html>` (none when following the system). */
  function apply(): void {
    const root = document.documentElement
    root.classList.remove('light', 'dark')
    if (preference.value !== 'system') root.classList.add(preference.value)
  }

  /** Loads the saved preference, starts following OS changes and applies the theme. */
  function init(): void {
    const saved = localStorage.getItem(THEME_STORAGE_KEY)
    if (isPreference(saved)) preference.value = saved
    const query = window.matchMedia(DARK_QUERY)
    systemDark.value = query.matches
    query.addEventListener('change', (event) => {
      systemDark.value = event.matches
    })
    apply()
  }

  /** Switches to the opposite of the theme that is showing now and remembers the choice. */
  function toggle(): void {
    preference.value = isDark.value ? 'light' : 'dark'
    localStorage.setItem(THEME_STORAGE_KEY, preference.value)
    apply()
  }

  return { preference, isDark, init, toggle }
})
