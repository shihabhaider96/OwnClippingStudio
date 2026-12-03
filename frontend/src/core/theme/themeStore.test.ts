import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { THEME_STORAGE_KEY, useThemeStore } from './themeStore'

/** Replaces matchMedia so tests control whether the OS prefers dark. */
function stubSystemDark(matches: boolean): void {
  vi.stubGlobal('matchMedia', () => ({ matches, addEventListener: vi.fn() }))
}

describe('themeStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    document.documentElement.className = ''
  })

  it('follows the system by default without setting a class', () => {
    stubSystemDark(true)
    const store = useThemeStore()
    store.init()
    expect(store.isDark).toBe(true)
    expect(document.documentElement.classList.contains('dark')).toBe(false)
  })

  it('toggles to the opposite theme, applies the class and remembers it', () => {
    stubSystemDark(true)
    const store = useThemeStore()
    store.init()
    store.toggle()
    expect(store.isDark).toBe(false)
    expect(document.documentElement.classList.contains('light')).toBe(true)
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('light')
    store.toggle()
    expect(document.documentElement.classList.contains('dark')).toBe(true)
  })

  it('restores a saved preference and ignores a corrupted one', () => {
    stubSystemDark(false)
    localStorage.setItem(THEME_STORAGE_KEY, 'dark')
    const store = useThemeStore()
    store.init()
    expect(store.isDark).toBe(true)

    setActivePinia(createPinia())
    localStorage.setItem(THEME_STORAGE_KEY, 'purple')
    const fresh = useThemeStore()
    fresh.init()
    expect(fresh.preference).toBe('system')
  })
})
