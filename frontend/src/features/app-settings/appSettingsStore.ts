import { defineStore } from 'pinia'
import { ref } from 'vue'
import { fetchAppSettings, saveAppSettings } from '@/core/api/jobClient'

/**
 * Single source of truth for the settings of the whole app (today only "Keep downloaded
 * videos"). The backend stores them; this store shows them and saves changes at once.
 */
export const useAppSettingsStore = defineStore('appSettings', () => {
  const keepDownloads = ref(false)
  /** True while a change is being saved, so the switch cannot be flipped twice. */
  const saving = ref(false)
  /** True when the last load or save failed. */
  const failed = ref(false)

  /** Reads the saved settings; on failure the defaults stay and `failed` is set. */
  async function load(): Promise<void> {
    try {
      keepDownloads.value = (await fetchAppSettings()).keepDownloads
      failed.value = false
    } catch {
      failed.value = true
    }
  }

  /** Turns "Keep downloaded videos" on or off; a failed save puts the old value back. */
  async function setKeepDownloads(value: boolean): Promise<void> {
    const previous = keepDownloads.value
    keepDownloads.value = value
    saving.value = true
    try {
      keepDownloads.value = (await saveAppSettings({ keepDownloads: value })).keepDownloads
      failed.value = false
    } catch {
      keepDownloads.value = previous
      failed.value = true
    } finally {
      saving.value = false
    }
  }

  return { keepDownloads, saving, failed, load, setKeepDownloads }
})
