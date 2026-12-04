/**
 * The templates of the Style step. The backend's `domain/template_catalog.py` is the rule; this
 * mirrors what the screen needs: the order of the cards and which templates take text.
 */
import type { CaptionTemplate } from '@/core/api/captionClient'
import type { IntroTemplate, OutroTemplate, PreviewPart } from '@/core/api/styleClient'

/** The most characters a template text can have. */
export const MAX_TEXT_LENGTH = 40

/** Intro templates in the order they are offered. */
export const INTRO_TEMPLATES: readonly IntroTemplate[] = [
  'none',
  'hook_text',
  'title_card',
  'zoom_punch_in',
  'fade_in',
]

/** Outro templates in the order they are offered. */
export const OUTRO_TEMPLATES: readonly OutroTemplate[] = [
  'none',
  'follow_for_more',
  'part_teaser',
  'fade_out',
]

/** Templates whose text the person can type. */
export type TextTemplate = 'hook_text' | 'title_card' | 'follow_for_more' | 'part_teaser'

/** Narrows a template to one with a text field, or `null`. */
export function textTemplate(template: IntroTemplate | OutroTemplate): TextTemplate | null {
  return template === 'hook_text' ||
    template === 'title_card' ||
    template === 'follow_for_more' ||
    template === 'part_teaser'
    ? template
    : null
}

/** Cuts a text to the allowed length, counting characters the way the backend does. */
export function limitText(text: string): string {
  return Array.from(text).slice(0, MAX_TEXT_LENGTH).join('')
}

/**
 * The part to preview: `preferred` when something is chosen for it, otherwise the first part
 * that has something (choosing "None" shows what is still styled).
 */
export function partToShow(
  preferred: PreviewPart,
  intro: IntroTemplate,
  outro: OutroTemplate,
  captions: CaptionTemplate,
  coldOpen = false,
): PreviewPart {
  const chosen: Record<PreviewPart, boolean> = {
    intro: intro !== 'none' || coldOpen,
    outro: outro !== 'none',
    captions: captions !== 'none',
  }
  if (chosen[preferred]) return preferred
  const other = (['intro', 'outro', 'captions'] as const).find((part) => chosen[part])
  if (other) return other
  return preferred === 'captions' ? 'intro' : preferred
}
