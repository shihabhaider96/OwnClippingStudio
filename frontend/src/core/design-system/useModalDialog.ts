import { nextTick, onMounted, watch, type Ref } from 'vue'

/**
 * Keeps a native `<dialog>` in step with its owner's `open` flag. A modal dialog gives focus
 * trapping, Escape and the return of focus to the button that opened it, all from the browser.
 * @param dialog the template ref of the `<dialog>` element
 * @param isOpen reads the owner's flag
 */
export function useModalDialog(
  dialog: Readonly<Ref<HTMLDialogElement | null>>,
  isOpen: () => boolean,
): void {
  /** Opens or closes the element when it differs from the flag. */
  function sync(): void {
    const element = dialog.value
    if (!element) return
    if (isOpen() && !element.open) element.showModal()
    if (!isOpen() && element.open) element.close()
  }

  onMounted(sync)
  watch(isOpen, () => nextTick(sync))
}
