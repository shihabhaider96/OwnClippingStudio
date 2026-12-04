/** Sample folders and graphics card data for stories and tests. */
import type { FoldersData, GraphicsData } from '@/core/api/storageClient'

/** Both folders on drive F, nothing moving. */
export const sampleFolders: FoldersData = {
  clips: { path: 'F:\\OwnClipping\\Clips', freeBytes: 401_000_000_000, note: null, wanted: null },
  work: { path: 'F:\\OwnClipping\\Data', freeBytes: 401_000_000_000, note: null, wanted: null },
  move: { status: 'idle', percent: 0, target: null, error: null },
}

/** Drive F is not there, so the earlier folders are used. */
export const fallbackFolders: FoldersData = {
  clips: {
    path: 'C:\\Users\\you\\Videos\\OwnClipping',
    freeBytes: 43_000_000_000,
    note: 'drive_missing',
    wanted: 'F:\\OwnClipping\\Clips',
  },
  work: {
    path: 'C:\\OwnClippingStudio\\data',
    freeBytes: 43_000_000_000,
    note: 'folder_unavailable',
    wanted: 'F:\\OwnClipping\\Data',
  },
  move: { status: 'idle', percent: 0, target: null, error: null },
}

/** A card that runs both exports and captions. */
export const sampleGraphics: GraphicsData = {
  enabled: true,
  gpu: {
    name: 'NVIDIA Quadro P1000',
    driver: '582.67',
    totalBytes: 4_294_967_296,
    freeBytes: 3_650_000_000,
  },
  export: { available: true, reason: null },
  captions: { available: true, reason: null },
}
