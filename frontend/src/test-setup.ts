import { vi } from 'vitest'

// jsdom has no matchMedia; the theme store needs it, so tests get a "light OS" by default.
vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: vi.fn() }))

// jsdom does not implement the modal <dialog> API that ConfirmDialog uses.
HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement): void {
  this.setAttribute('open', '')
}
HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement): void {
  this.removeAttribute('open')
}
