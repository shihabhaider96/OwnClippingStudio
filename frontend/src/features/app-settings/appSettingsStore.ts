import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { CaptionLanguage } from '@/core/api/captionClient'
import { fetchAppSettings, saveAppSettings, type AppSettingsData } from '@/core/api/jobClient'

/**
 * Single source of truth for the settings of the whole app: "Keep downloaded videos", "My videos
 * are usually in" and "Hide bad words in captions". The backend stores them; this store shows
 * them and saves each change at once.
 */
export const useAppSettingsStore = defineStore('appSettings', () => {
  const keepDownloads = ref(false)
  const myLanguage = ref<CaptionLanguage>('auto')
  const hideBadWords = ref(true)
  /** True while a change is being saved, so a switch cannot be flipped twice. */
  const saving = ref(false)
  /** True when the last load or save failed. */
  const failed = ref(false)

  /** Shows what the backend answered. */
  function show(data: AppSettingsData): void {
    keepDownloads.value = data.keepDownloads
    myLanguage.value = data.myLanguage
    hideBadWords.value = data.hideBadWords
  }

  /** Reads the saved settings; on failure the defaults stay and `failed` is set. */
  async function load(): Promise<void> {
    try {
      show(await fetchAppSettings())
      failed.value = false
    } catch {
      failed.value = true
    }
  }

  /** Saves one change; a failed save puts the old values back. */
  async function save(change: Partial<AppSettingsData>): Promise<void> {
    const previous: AppSettingsData = {
      keepDownloads: keepDownloads.value,
      myLanguage: myLanguage.value,
      hideBadWords: hideBadWords.value,
    }
    show({ ...previous, ...change })
    saving.value = true
    try {
      show(await saveAppSettings(change))
      failed.value = false
    } catch {
      show(previous)
      failed.value = true
    } finally {
      saving.value = false
    }
  }

  /** Turns "Keep downloaded videos" on or off. */
  function setKeepDownloads(value: boolean): Promise<void> {
    return save({ keepDownloads: value })
  }

  /** Chooses the language the person's videos are usually in. */
  function setMyLanguage(value: CaptionLanguage): Promise<void> {
    return save({ myLanguage: value })
  }

  /** Turns "Hide bad words in captions" on or off. */
  function setHideBadWords(value: boolean): Promise<void> {
    return save({ hideBadWords: value })
  }

  return {
    keepDownloads,
    myLanguage,
    hideBadWords,
    saving,
    failed,
    load,
    setKeepDownloads,
    setMyLanguage,
    setHideBadWords,
  }
})
