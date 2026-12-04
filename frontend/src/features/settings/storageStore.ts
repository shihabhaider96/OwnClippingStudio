import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { ApiError, BACKEND_UNREACHABLE } from '@/core/api/client'
import {
  chooseClipsFolder,
  fetchFolders,
  fetchGraphics,
  followMove,
  moveWorkFolder,
  pickFolder,
  saveGraphics,
  type FolderKind,
  type FoldersData,
  type GraphicsData,
} from '@/core/api/storageClient'

/** Reasons a folder or graphics card action failed that the panel has a text for. */
export const STORAGE_ERROR_CODES = [
  'busy',
  'bad_folder',
  'folder_not_writable',
  'folders_overlap',
  'not_enough_space_to_move',
  'move_failed',
  'unknown',
  BACKEND_UNREACHABLE,
] as const

/** Union of the panel's folder error codes. */
export type StorageErrorCode = (typeof STORAGE_ERROR_CODES)[number]

/** How often the graphics card is asked again while it is still being checked. */
const CHECK_AGAIN_MS = 1500

/** Turns a backend code into one the panel knows. */
function knownCode(code: string | null): StorageErrorCode {
  return STORAGE_ERROR_CODES.find((known) => known === code) ?? 'unknown'
}

/** Turns anything thrown by the panel's requests into a known code. */
function toErrorCode(error: unknown): StorageErrorCode {
  return knownCode(error instanceof ApiError ? error.code : null)
}

/**
 * Single source of truth for the folders and the graphics card in the Settings panel. The backend
 * owns both; a running move is followed only while the panel is open.
 */
export const useStorageStore = defineStore('storage', () => {
  const folders = ref<FoldersData | null>(null)
  const graphics = ref<GraphicsData | null>(null)
  /** The folder whose dialog or change is in progress. */
  const changing = ref<FolderKind | null>(null)
  const foldersError = ref<StorageErrorCode | null>(null)
  const graphicsError = ref<StorageErrorCode | null>(null)

  const moving = computed(() => folders.value?.move.status === 'moving')

  let opened = false
  let stopFollowing: (() => void) | null = null
  let checkTimer: ReturnType<typeof setTimeout> | null = null

  /** Closes the progress stream; the move itself keeps running in the backend. */
  function unfollow(): void {
    stopFollowing?.()
    stopFollowing = null
  }

  /** Reads the folders again and keeps the answer. */
  async function loadFolders(): Promise<void> {
    try {
      apply(await fetchFolders())
    } catch (caught) {
      foldersError.value = toErrorCode(caught)
    }
  }

  /** Shows the folders and follows a running move. */
  function apply(next: FoldersData): void {
    folders.value = next
    if (next.move.status === 'failed') foldersError.value = knownCode(next.move.error)
    if (next.move.status !== 'moving' || stopFollowing || !opened) return
    stopFollowing = followMove(
      (move) => {
        if (folders.value) folders.value = { ...folders.value, move }
        if (move.status === 'moving') return
        stopFollowing = null
        // The paths and the free space changed with the end of the move.
        void loadFolders()
      },
      () => {
        stopFollowing = null
        foldersError.value = BACKEND_UNREACHABLE
      },
    )
  }

  /** Reads the graphics card, again and again while the backend is still checking it. */
  async function loadGraphics(): Promise<void> {
    if (checkTimer) clearTimeout(checkTimer)
    checkTimer = null
    try {
      const next = await fetchGraphics()
      graphics.value = next
      const checking = [next.export, next.captions].some((part) => part.reason === 'checking')
      if (checking && opened) checkTimer = setTimeout(() => void loadGraphics(), CHECK_AGAIN_MS)
    } catch (caught) {
      graphics.value = null
      graphicsError.value = toErrorCode(caught)
    }
  }

  /** Reads everything; called every time the panel opens. */
  async function open(): Promise<void> {
    opened = true
    foldersError.value = null
    graphicsError.value = null
    await Promise.all([loadFolders(), loadGraphics()])
  }

  /** Stops following and asking; called when the panel closes. */
  function close(): void {
    opened = false
    unfollow()
    if (checkTimer) clearTimeout(checkTimer)
    checkTimer = null
  }

  /** Opens the folder dialog and applies the chosen folder; closing the dialog changes nothing. */
  async function choose(kind: FolderKind): Promise<void> {
    if (changing.value) return
    changing.value = kind
    foldersError.value = null
    try {
      const path = await pickFolder(kind)
      if (path === null) return
      apply(await (kind === 'clips' ? chooseClipsFolder(path) : moveWorkFolder(path)))
    } catch (caught) {
      foldersError.value = toErrorCode(caught)
    } finally {
      changing.value = null
    }
  }

  /** Turns "Use graphics card" on or off. */
  async function setUseGpu(enabled: boolean): Promise<void> {
    graphicsError.value = null
    try {
      graphics.value = await saveGraphics(enabled)
    } catch (caught) {
      graphicsError.value = toErrorCode(caught)
    }
  }

  return {
    folders,
    graphics,
    changing,
    moving,
    foldersError,
    graphicsError,
    open,
    close,
    choose,
    setUseGpu,
  }
})
