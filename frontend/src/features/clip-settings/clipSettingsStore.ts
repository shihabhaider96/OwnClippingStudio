import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { ApiError, BACKEND_UNREACHABLE } from '@/core/api/client'
import {
  fetchClipSettings,
  saveClipSettings,
  type ClipRangeData,
  type ClipSettingsData,
  type OutputMode,
  type SplitMode,
} from '@/core/api/clipSettingsClient'
import { clamp } from '@/core/utils/range'
import { useMomentsStore } from '@/features/moments/momentsStore'
import { useSourceStore } from '@/features/source/sourceStore'
import {
  DEFAULT_COUNT,
  DEFAULT_CROP_POSITION,
  DEFAULT_LENGTH,
  MAX_CLIPS,
  MIN_CLIP_SECONDS,
  PRESET_LENGTHS,
  lastClipIsShort,
  manualClipError,
  maxCount,
  resolveCount,
  resolveLength,
  splitClips,
  visibleCounts,
  visibleLengths,
  wholeSeconds,
  type ManualClipError,
} from './splitMath'

/** Wait this long after the last change before saving, so typing and dragging send one request. */
const SAVE_DELAY_MS = 250
/** A new manual clip is this long (shorter when the video ends sooner). */
const NEW_CLIP_SECONDS = 30

/** Error codes the screen has a friendly text for (the backend's settings codes plus two own ones). */
export const SETTINGS_ERROR_CODES = [
  'no_source',
  'no_clips',
  'too_many_clips',
  'bad_length',
  'bad_count',
  'bad_start',
  'clip_not_before_end',
  'clip_out_of_range',
  'bad_crop_position',
  'vertical_mode_on_vertical_source',
  'unknown',
  BACKEND_UNREACHABLE,
] as const

/** Union of the settings error codes. */
export type SettingsErrorCode = (typeof SETTINGS_ERROR_CODES)[number]

/** Turns anything thrown while saving into a known error code. */
function toSettingsErrorCode(error: unknown): SettingsErrorCode {
  const code = error instanceof ApiError ? error.code : null
  return SETTINGS_ERROR_CODES.find((known) => known === code) ?? 'unknown'
}

/** A request for the preview player to jump to a moment; `token` makes repeats distinct. */
export interface SeekRequest {
  seconds: number
  token: number
}

/**
 * Single source of truth for the Clip Settings step. It follows the chosen video: a new video
 * starts with defaults, the same video gets its saved settings back after a page reload. Every
 * change is normalized (hidden presets, clip counts that do not fit, vertical videos) and then
 * saved to the backend after a short pause.
 */
export const useClipSettingsStore = defineStore('clipSettings', () => {
  const sourceStore = useSourceStore()
  const momentsStore = useMomentsStore()

  const splitMode = ref<SplitMode>('auto')
  const lengthSeconds = ref(DEFAULT_LENGTH)
  /** True while "Custom" is the chosen length chip (its time field is shown). */
  const customLength = ref(false)
  const clipCount = ref(DEFAULT_COUNT)
  const startFrom = ref(0)
  const manualClips = ref<ClipRangeData[]>([])
  const outputMode = ref<OutputMode>('fit_blur')
  const cropPosition = ref(DEFAULT_CROP_POSITION)
  /** Index of the manual clip being edited, or `null`. */
  const selectedIndex = ref<number | null>(null)
  const seek = ref<SeekRequest | null>(null)
  const saveError = ref<SettingsErrorCode | null>(null)
  /** True once the saved settings of the current video were loaded (or found to be none). */
  const loaded = ref(false)

  let loadedForSource: string | null = null
  let saveTimer: ReturnType<typeof setTimeout> | undefined
  let seekCounter = 0

  const source = computed(() => sourceStore.source)
  const total = computed(() => wholeSeconds(source.value?.durationSeconds ?? 0))
  const sourceVertical = computed(() => source.value?.isVertical === true)
  const lengthChips = computed(() => visibleLengths(total.value))
  const maxClips = computed(() => maxCount(total.value, lengthSeconds.value, startFrom.value))
  const countChips = computed(() => visibleCounts(maxClips.value))
  const clips = computed<ClipRangeData[]>(() => {
    if (splitMode.value === 'moments') return momentsStore.clips
    return splitMode.value === 'manual'
      ? manualClips.value
      : splitClips(total.value, lengthSeconds.value, clipCount.value, startFrom.value)
  })
  const lastShort = computed(
    () => splitMode.value === 'auto' && lastClipIsShort(clips.value, lengthSeconds.value),
  )
  /** The problem of each manual clip, in list order. */
  const manualErrors = computed<(ManualClipError | null)[]>(() =>
    manualClips.value.map((clip) => manualClipError(clip.start, clip.end, total.value)),
  )
  const isValid = computed(
    () =>
      source.value?.isClippable === true &&
      clips.value.length > 0 &&
      (splitMode.value !== 'manual' || manualErrors.value.every((error) => error === null)),
  )
  /** Where the first clip begins: the moment the output preview shows. */
  const firstClipStart = computed(() => clips.value[0]?.start ?? 0)

  /** Brings every value back into the range that is valid for the current video. */
  function normalize(): void {
    if (sourceVertical.value && outputMode.value !== 'original') outputMode.value = 'original'
    cropPosition.value = clamp(Math.round(cropPosition.value), 0, 100)
    if (total.value <= 0) return
    startFrom.value = clamp(Math.round(startFrom.value), 0, total.value - 1)
    lengthSeconds.value = customLength.value
      ? clamp(Math.round(lengthSeconds.value), MIN_CLIP_SECONDS, total.value)
      : resolveLength(lengthSeconds.value, total.value)
    clipCount.value = resolveCount(clipCount.value, maxClips.value)
    if (selectedIndex.value !== null && selectedIndex.value >= manualClips.value.length) {
      selectedIndex.value = manualClips.value.length > 0 ? manualClips.value.length - 1 : null
    }
  }

  /** The current values in the shape the backend stores. */
  function snapshot(sourceId: string): ClipSettingsData {
    return {
      sourceId,
      splitMode: splitMode.value,
      lengthSeconds: lengthSeconds.value,
      clipCount: clipCount.value,
      startFrom: startFrom.value,
      manualClips: manualClips.value.map(({ start, end }) => ({ start, end })),
      outputMode: outputMode.value,
      cropPosition: cropPosition.value,
    }
  }

  /**
   * Saves right away; a refusal is shown as `saveError` instead of being swallowed. "Find
   * moments" is saved even before anything is picked, so the mode is remembered during a search;
   * the backend takes the picked moments from its own list.
   */
  async function saveNow(): Promise<void> {
    if (splitMode.value === 'moments') await momentsStore.settled()
    const current = source.value
    const savable = isValid.value || splitMode.value === 'moments'
    if (!current || !loaded.value || !savable) return
    try {
      await saveClipSettings(snapshot(current.id))
      saveError.value = null
    } catch (caught) {
      saveError.value = toSettingsErrorCode(caught)
    }
  }

  /** Saves after a short pause (many quick changes become one request). */
  function scheduleSave(): void {
    clearTimeout(saveTimer)
    saveTimer = setTimeout(() => void saveNow(), SAVE_DELAY_MS)
  }

  /** Normalizes after a change and saves it. */
  function changed(): void {
    normalize()
    scheduleSave()
  }

  /** Puts defaults back (a new video starts clean). */
  function reset(): void {
    splitMode.value = 'auto'
    lengthSeconds.value = DEFAULT_LENGTH
    customLength.value = false
    clipCount.value = DEFAULT_COUNT
    startFrom.value = 0
    manualClips.value = []
    outputMode.value = 'fit_blur'
    cropPosition.value = DEFAULT_CROP_POSITION
    selectedIndex.value = null
    saveError.value = null
  }

  /** Applies saved settings; a length that is not a preset was a custom one. */
  function apply(data: ClipSettingsData): void {
    splitMode.value = data.splitMode
    lengthSeconds.value = data.lengthSeconds
    customLength.value = !(PRESET_LENGTHS as readonly number[]).includes(data.lengthSeconds)
    clipCount.value = data.clipCount
    startFrom.value = data.startFrom
    manualClips.value = data.manualClips
    outputMode.value = data.outputMode
    cropPosition.value = data.cropPosition
    selectedIndex.value = null
  }

  /** Loads what the backend saved for the video `sourceId`, or starts from the defaults. */
  async function load(sourceId: string): Promise<void> {
    loaded.value = false
    reset()
    loadedForSource = sourceId
    try {
      const saved = await fetchClipSettings()
      if (loadedForSource !== sourceId) return
      if (saved && saved.sourceId === sourceId) apply(saved)
    } catch (caught) {
      if (loadedForSource !== sourceId) return
      saveError.value = toSettingsErrorCode(caught)
    }
    normalize()
    loaded.value = true
    scheduleSave()
  }

  // Follow the video: reload when another one is chosen, forget everything when it is removed.
  watch(
    () => source.value?.id ?? null,
    (id) => {
      clearTimeout(saveTimer)
      if (id === null) {
        loadedForSource = null
        loaded.value = false
        reset()
        return
      }
      void load(id)
    },
    { immediate: true },
  )

  // The moments are asked for only when they are the chosen way.
  watch(
    () => [splitMode.value, source.value?.id ?? null] as const,
    ([mode]) => {
      if (mode === 'moments') void momentsStore.ensureLoaded()
    },
  )

  // The backend takes the clips from the picked moments, so a new pick is saved again.
  watch(
    () => momentsStore.revision,
    () => {
      if (splitMode.value === 'moments' && loaded.value) scheduleSave()
    },
  )

  /** Chooses auto split, manual or found moments. */
  function setSplitMode(mode: SplitMode): void {
    splitMode.value = mode
    if (mode === 'manual' && manualClips.value.length === 0) addManualClip()
    else changed()
  }

  /** Chooses a length chip: a preset, or `'custom'` to show the time field. */
  function chooseLength(choice: number | 'custom'): void {
    if (choice === 'custom') {
      customLength.value = true
    } else {
      customLength.value = false
      lengthSeconds.value = choice
    }
    changed()
  }

  /** Sets a custom length in seconds. */
  function setCustomLength(seconds: number): void {
    customLength.value = true
    lengthSeconds.value = seconds
    changed()
  }

  /** Sets how many clips to make. */
  function setClipCount(count: number): void {
    clipCount.value = count
    changed()
  }

  /** Makes as many clips as fit ("Use all"). */
  function useAll(): void {
    setClipCount(maxClips.value)
  }

  /** Sets where the first clip begins. */
  function setStartFrom(seconds: number): void {
    startFrom.value = seconds
    changed()
  }

  /** Asks the preview player to jump to `seconds`. */
  function seekTo(seconds: number): void {
    seekCounter += 1
    seek.value = { seconds, token: seekCounter }
  }

  /** Chooses a manual clip for editing and moves the player to its start. */
  function selectClip(index: number): void {
    const clip = manualClips.value[index]
    if (!clip) return
    selectedIndex.value = index
    seekTo(clip.start)
  }

  /** Adds a manual clip after the last one (or at the start) and selects it. */
  function addManualClip(): void {
    if (manualClips.value.length >= MAX_CLIPS || total.value <= MIN_CLIP_SECONDS) return
    const lastEnd = manualClips.value[manualClips.value.length - 1]?.end ?? 0
    const start = lastEnd >= total.value ? Math.max(0, total.value - NEW_CLIP_SECONDS) : lastEnd
    const end = Math.min(start + NEW_CLIP_SECONDS, total.value)
    manualClips.value = [...manualClips.value, { start, end }]
    selectClip(manualClips.value.length - 1)
    changed()
  }

  /** Changes one manual clip (typing a time or dragging a handle). */
  function updateManualClip(index: number, change: Partial<ClipRangeData>): void {
    const clip = manualClips.value[index]
    if (!clip) return
    manualClips.value = manualClips.value.map((item, i) =>
      i === index ? { ...item, ...change } : item,
    )
    if (change.start !== undefined) seekTo(change.start)
    changed()
  }

  /** Deletes one manual clip (the screen asks for confirmation first). */
  function removeManualClip(index: number): void {
    manualClips.value = manualClips.value.filter((_, i) => i !== index)
    selectedIndex.value = null
    changed()
  }

  /** Chooses how clips are framed. */
  function setOutputMode(mode: OutputMode): void {
    outputMode.value = mode
    changed()
  }

  /** Sets the left-to-right position of the center crop (0 to 100). */
  function setCropPosition(position: number): void {
    cropPosition.value = position
    changed()
  }

  return {
    splitMode,
    lengthSeconds,
    customLength,
    clipCount,
    startFrom,
    manualClips,
    outputMode,
    cropPosition,
    selectedIndex,
    seek,
    saveError,
    loaded,
    total,
    sourceVertical,
    lengthChips,
    maxClips,
    countChips,
    clips,
    lastShort,
    manualErrors,
    isValid,
    firstClipStart,
    setSplitMode,
    chooseLength,
    setCustomLength,
    setClipCount,
    useAll,
    setStartFrom,
    selectClip,
    addManualClip,
    updateManualClip,
    removeManualClip,
    setOutputMode,
    setCropPosition,
    saveNow,
  }
})
