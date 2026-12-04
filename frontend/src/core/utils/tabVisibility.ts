import { onMounted, onUnmounted } from 'vue'

/**
 * Runs `refresh` whenever the person comes back to this browser tab. Another tab may have
 * chosen a different video or started a job meanwhile; the backend is the truth.
 */
export function useOnTabVisible(refresh: () => void): void {
  /** Reacts only to becoming visible, not to being hidden. */
  function onChange(): void {
    if (document.visibilityState === 'visible') refresh()
  }

  onMounted(() => document.addEventListener('visibilitychange', onChange))
  onUnmounted(() => document.removeEventListener('visibilitychange', onChange))
}
