import { onScopeDispose, ref, watch, type Ref } from 'vue'

/**
 * A copy of `source()` that follows it only after it stayed still for `delayMs`. Used so a slider
 * drag asks the backend for ONE preview picture when it stops, not for every pixel it passes.
 * @param source getter of the live value
 * @param delayMs how long the value must stay unchanged
 */
export function useDebouncedValue<T>(source: () => T, delayMs: number): Ref<T> {
  const settled = ref(source()) as Ref<T>
  let timer: ReturnType<typeof setTimeout> | undefined
  watch(source, (value) => {
    clearTimeout(timer)
    timer = setTimeout(() => {
      settled.value = value
    }, delayMs)
  })
  onScopeDispose(() => clearTimeout(timer))
  return settled
}
