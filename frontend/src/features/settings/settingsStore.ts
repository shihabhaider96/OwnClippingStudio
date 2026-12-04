import { defineStore } from 'pinia'
import { ref } from 'vue'
import { ApiError, BACKEND_UNREACHABLE } from '@/core/api/client'
import {
  clearTemporaryFiles,
  fetchTemporaryFiles,
  type TemporaryFilesData,
} from '@/core/api/maintenanceClient'
import { updateYtDlp } from '@/core/api/sourceClient'
import { useHealthStore } from '@/features/health/healthStore'

/** Reasons a Settings action failed that the panel has a text for. */
export const SETTINGS_PANEL_ERROR_CODES = [
  'busy',
  'no_internet',
  'update_failed',
  'unknown',
  BACKEND_UNREACHABLE,
] as const

/** Union of the panel's error codes. */
export type SettingsPanelErrorCode = (typeof SETTINGS_PANEL_ERROR_CODES)[number]

/** Turns anything thrown by the panel's requests into a known code. */
function toErrorCode(error: unknown): SettingsPanelErrorCode {
  const code = error instanceof ApiError ? error.code : null
  return SETTINGS_PANEL_ERROR_CODES.find((known) => known === code) ?? 'unknown'
}

/**
 * Single source of truth for the Settings panel: the yt-dlp update and the temporary files.
 * Tool versions come from the health store.
 */
export const useSettingsStore = defineStore('settings', () => {
  const health = useHealthStore()

  const files = ref<TemporaryFilesData | null>(null)
  /** True when "Clear temporary files" should also delete the kept downloads. */
  const includeKept = ref(false)
  const updating = ref(false)
  const clearing = ref(false)
  /** Version installed by the last update, or `null`. */
  const updatedVersion = ref<string | null>(null)
  /** Bytes freed by the last clean-up, or `null`. */
  const freedBytes = ref<number | null>(null)
  const updateError = ref<SettingsPanelErrorCode | null>(null)
  const filesError = ref<SettingsPanelErrorCode | null>(null)

  /** Reads the current numbers; called every time the panel opens. */
  async function open(): Promise<void> {
    updatedVersion.value = null
    freedBytes.value = null
    updateError.value = null
    filesError.value = null
    includeKept.value = false
    void health.refresh()
    try {
      files.value = await fetchTemporaryFiles()
    } catch (caught) {
      files.value = null
      filesError.value = toErrorCode(caught)
    }
  }

  /** Updates yt-dlp, then reads the tool versions again. */
  async function update(): Promise<void> {
    updating.value = true
    updatedVersion.value = null
    updateError.value = null
    try {
      updatedVersion.value = await updateYtDlp()
      await health.refresh()
    } catch (caught) {
      updateError.value = toErrorCode(caught)
    } finally {
      updating.value = false
    }
  }

  /** Deletes the temporary files and shows how much that freed. */
  async function clear(): Promise<void> {
    clearing.value = true
    freedBytes.value = null
    filesError.value = null
    try {
      const result = await clearTemporaryFiles(includeKept.value)
      files.value = { temporaryBytes: result.temporaryBytes, keptBytes: result.keptBytes }
      freedBytes.value = result.freedBytes
      includeKept.value = false
    } catch (caught) {
      filesError.value = toErrorCode(caught)
    } finally {
      clearing.value = false
    }
  }

  return {
    files,
    includeKept,
    updating,
    clearing,
    updatedVersion,
    freedBytes,
    updateError,
    filesError,
    open,
    update,
    clear,
  }
})
