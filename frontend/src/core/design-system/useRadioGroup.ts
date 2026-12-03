/** One choice in a single-select group (chips, segments). */
export interface RadioOption<T> {
  /** Value reported when this option is chosen. */
  value: T
  /** Visible text. */
  label: string
  /** Disabled options are skipped by the keyboard and cannot be chosen. */
  disabled?: boolean
}

/**
 * Finds the option to move to for an arrow/Home/End key, skipping disabled options and wrapping
 * around at the ends.
 * @returns the target index, or `null` when the key is not a navigation key or nothing is enabled.
 */
export function nextEnabledIndex<T>(
  options: RadioOption<T>[],
  from: number,
  key: string,
): number | null {
  const count = options.length
  const step =
    key === 'ArrowRight' || key === 'ArrowDown'
      ? 1
      : key === 'ArrowLeft' || key === 'ArrowUp'
        ? -1
        : 0
  if (key === 'Home' || key === 'End') {
    const ordered = key === 'Home' ? options.map((_, i) => i) : options.map((_, i) => count - 1 - i)
    return ordered.find((i) => !options[i].disabled) ?? null
  }
  if (step === 0) return null
  for (let offset = 1; offset <= count; offset += 1) {
    const index = (((from + step * offset) % count) + count) % count
    if (!options[index].disabled) return index
  }
  return null
}

/**
 * Shared keyboard behaviour of the WAI-ARIA radio group pattern: only the chosen option is in the
 * tab order (roving tabindex), arrow keys move the choice and the focus together.
 * @param options getter for the current options
 * @param current getter for the chosen value
 * @param select called with the value the keyboard chose
 */
export function useRadioGroup<T>(
  options: () => RadioOption<T>[],
  current: () => T | undefined,
  select: (value: T) => void,
) {
  /** Tab index for the option at `index`: 0 for the chosen (or first enabled) one, else -1. */
  function tabIndexFor(index: number): 0 | -1 {
    const list = options()
    const chosen = list.findIndex((option) => option.value === current() && !option.disabled)
    const active = chosen >= 0 ? chosen : list.findIndex((option) => !option.disabled)
    return index === active ? 0 : -1
  }

  /** Handles arrow/Home/End on the option at `index`: chooses and focuses the target option. */
  function onKeydown(event: KeyboardEvent, index: number): void {
    const target = nextEnabledIndex(options(), index, event.key)
    if (target === null) return
    event.preventDefault()
    select(options()[target].value)
    const group = (event.currentTarget as HTMLElement).parentElement
    group?.querySelectorAll<HTMLElement>('[role="radio"]')[target]?.focus()
  }

  return { tabIndexFor, onKeydown }
}
