import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { contrastRatio, parseHex } from './contrast'

/** The real stylesheet, so the test can never drift from what the app ships. */
const tokensCss = readFileSync(resolve(process.cwd(), 'src/core/design-system/tokens.css'), 'utf-8')

/** AA minimum for normal text. */
const TEXT = 4.5
/** AA minimum for large text and for UI parts such as borders, icons and focus rings. */
const UI = 3

/** Both theme values of one color token, read straight from tokens.css. */
function tokenValues(name: string): { light: string; dark: string } {
  const hex = String.raw`(#[0-9a-fA-F]{6})`
  const pair = new RegExp(String.raw`--${name}:\s*light-dark\(\s*${hex}\s*,\s*${hex}\s*\)`).exec(
    tokensCss,
  )
  if (pair) return { light: pair[1], dark: pair[2] }
  const single = new RegExp(String.raw`--${name}:\s*${hex}\s*;`).exec(tokensCss)
  if (single) return { light: single[1], dark: single[1] }
  throw new Error(`Color token --${name} not found in tokens.css as a hex value`)
}

/** Text colors that must be readable (4.5:1) on every surface they are drawn on. */
const TEXT_PAIRS: [string, string[]][] = [
  [
    'color-text',
    [
      'color-bg',
      'color-surface',
      'color-surface-muted',
      'color-primary-soft',
      'color-success-soft',
      'color-warning-soft',
      'color-danger-soft',
      'color-info-soft',
    ],
  ],
  ['color-text-muted', ['color-bg', 'color-surface', 'color-surface-muted', 'color-primary-soft']],
  ['color-on-primary', ['color-primary', 'color-primary-hover']],
  ['color-primary', ['color-bg', 'color-surface']],
  ['color-success', ['color-bg', 'color-surface']],
  ['color-warning', ['color-bg', 'color-surface']],
  ['color-danger', ['color-bg', 'color-surface', 'color-primary-soft']],
  ['color-info', ['color-bg', 'color-surface']],
  ['color-category-funny', ['color-surface', 'color-surface-muted']],
  ['color-category-angry', ['color-surface', 'color-surface-muted']],
  ['color-category-emotional', ['color-surface', 'color-surface-muted']],
  ['color-category-story', ['color-surface', 'color-surface-muted']],
  ['color-category-opinion', ['color-surface', 'color-surface-muted']],
  ['color-category-tip', ['color-surface', 'color-surface-muted']],
  ['color-category-surprising', ['color-surface', 'color-surface-muted']],
]

/** Non-text parts (borders of inputs, icons, focus ring, progress bars) need 3:1. */
const UI_PAIRS: [string, string[]][] = [
  ['color-border-strong', ['color-bg', 'color-surface']],
  ['color-focus', ['color-bg', 'color-surface', 'color-surface-muted', 'color-primary-soft']],
  ['color-primary', ['color-surface-muted', 'color-primary-soft']],
  ['color-success', ['color-surface-muted', 'color-success-soft']],
  ['color-warning', ['color-warning-soft']],
  ['color-danger', ['color-surface-muted', 'color-danger-soft']],
  ['color-info', ['color-info-soft']],
]

/** Expands the table into one named case per (theme, foreground, background). */
function cases(table: [string, string[]][]): [string, string, string, 'light' | 'dark'][] {
  return table.flatMap(([fg, backgrounds]) =>
    backgrounds.flatMap((bg) =>
      (['light', 'dark'] as const).map((theme): [string, string, string, 'light' | 'dark'] => [
        `${theme}: --${fg} on --${bg}`,
        fg,
        bg,
        theme,
      ]),
    ),
  )
}

describe('design tokens meet WCAG AA contrast', () => {
  it.each(cases(TEXT_PAIRS))('%s is at least 4.5:1', (_label, fg, bg, theme) => {
    const ratio = contrastRatio(parseHex(tokenValues(fg)[theme]), parseHex(tokenValues(bg)[theme]))
    expect(ratio).toBeGreaterThanOrEqual(TEXT)
  })

  it.each(cases(UI_PAIRS))('%s is at least 3:1', (_label, fg, bg, theme) => {
    const ratio = contrastRatio(parseHex(tokenValues(fg)[theme]), parseHex(tokenValues(bg)[theme]))
    expect(ratio).toBeGreaterThanOrEqual(UI)
  })

  it('keeps thumbnail badge text readable over the darkest and lightest images', () => {
    const alpha = Number(/--color-scrim:\s*rgb\(0 0 0 \/ ([\d.]+)\)/.exec(tokensCss)?.[1])
    expect(alpha).toBeGreaterThan(0)
    const text = parseHex(tokenValues('color-on-scrim').light)
    // Worst case behind a translucent black badge is a pure white image.
    const overWhite = { r: 255 * (1 - alpha), g: 255 * (1 - alpha), b: 255 * (1 - alpha) }
    expect(contrastRatio(text, overWhite)).toBeGreaterThanOrEqual(TEXT)
  })
})
