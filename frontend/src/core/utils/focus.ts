/** Id of the main content of every screen. */
export const MAIN_CONTENT_ID = 'main-content'

/**
 * Moves keyboard and screen reader focus to the screen's content. Used after a step change and
 * after the element that had focus was removed (for example a deleted clip), so focus is never
 * lost at the top of the document.
 */
export function focusMainContent(): void {
  document.getElementById(MAIN_CONTENT_ID)?.focus()
}
