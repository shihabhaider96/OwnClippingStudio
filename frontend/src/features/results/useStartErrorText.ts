import { computed, type ComputedRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatBytes } from '@/core/utils/bytes'
import { useJobStore } from './jobStore'

/**
 * Why the job could not start, in words (with the disk numbers when the disk is too small), or
 * `null`. Used by the screen that holds the "Create" button.
 */
export function useStartErrorText(): ComputedRef<string | null> {
  const { t } = useI18n()
  const jobStore = useJobStore()
  return computed(() => {
    const code = jobStore.startError
    if (!code) return null
    if (code !== 'not_enough_space') return t(`style.startErrors.${code}`)
    const shortage = jobStore.shortage
    return shortage
      ? t('style.startErrors.not_enough_space', {
          needed: formatBytes(shortage.needed),
          free: formatBytes(shortage.free),
        })
      : t('style.startErrors.not_enough_space_unknown')
  })
}
