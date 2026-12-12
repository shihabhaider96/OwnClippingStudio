import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { DEFAULT_CAPTION_SETTINGS, type CaptionSettingsData } from '@/core/api/captionClient'
import { ApiError, BACKEND_UNREACHABLE } from '@/core/api/client'
import {
  cancelPreview,
  fetchStyle,
  followPreview,
  previewFileUrl,
  saveStyle,
  startPreview,
  type IntroTemplate,
  type OutroTemplate,
  type PreviewPart,
  type PreviewState,
  type StyleData,
} from '@/core/api/styleClient'
import { useAppSettingsStore } from '@/features/app-settings/appSettingsStore'
import { useCaptionStore } from '@/features/captions/captionStore'
import { useClipSettingsStore } from '@/features/clip-settings/clipSettingsStore'
import { useMomentsStore } from '@/features/moments/momentsStore'
import { useSourceStore } from '@/features/source/sourceStore'
import { limitText, partToShow } from './templates'

/** Wait this long after the last change before saving, so typing sends one request. */
const SAVE_DELAY_MS = 250
/** Wait this long after the last change before rendering, so typing starts one render. */
export const PREVIEW_DELAY_MS = 800

/** Reasons the style could not be saved that the screen has a text for. */
export const STYLE_ERROR_CODES = [
  'no_source',
  'text_too_long',
  'unknown',
  BACKEND_UNREACHABLE,
] as const

/** Union of the style error codes. */
export type StyleErrorCode = (typeof STYLE_ERROR_CODES)[number]

/** Turns anything thrown while saving into a known code. */
function toStyleErrorCode(error: unknown): StyleErrorCode {
  const code = error instanceof ApiError ? error.code : null
  return STYLE_ERROR_CODES.find((known) => known === code) ?? 'unknown'
}

/** What the preview area is doing; the last finished video stays visible in every phase. */
export type PreviewPhase = 'idle' | 'preparing' | 'waiting' | 'failed'

/**
 * Single source of truth for the Style step. It follows the chosen video (a new video starts
 * without a style), saves every change after a short pause, and keeps the preview current while
 * the screen is open: a change cancels the render that is running at once and starts a new one
 * after `PREVIEW_DELAY_MS`.
 */
export const useStyleStore = defineStore('style', () => {
  const sourceStore = useSourceStore()
  const appSettings = useAppSettingsStore()
  const clipSettings = useClipSettingsStore()
  const captionStore = useCaptionStore()
  const momentsStore = useMomentsStore()

  const intro = ref<IntroTemplate>('none')
  const outro = ref<OutroTemplate>('none')
  const introText = ref('')
  const outroText = ref('')
  const captions = ref<CaptionSettingsData>({ ...DEFAULT_CAPTION_SETTINGS })
  /** For clips made from moments: each shows its own hook line with "Hook text". */
  const aiHook = ref(true)
  /** For clips made from moments: the most striking line is played first. */
  const coldOpen = ref(false)
  /** Which part of the first clip the preview shows. */
  const part = ref<PreviewPart>('intro')
  const loaded = ref(false)
  const saveError = ref<StyleErrorCode | null>(null)
  /** Address of the last finished preview video, or `null` when there is none. */
  const previewSrc = ref<string | null>(null)
  const previewPhase = ref<PreviewPhase>('idle')
  /** True while the Style screen is open; nothing is rendered otherwise. */
  const previewing = ref(false)
  /** The words the caption preview shows while there are no captions (an interface text). */
  let sampleText = ''
  /** Raised by "Try again" to render the same preview once more. */
  const attempt = ref(0)

  const source = computed(() => sourceStore.source)
  /** True when the clips are found moments. */
  const forMoments = computed(() => clipSettings.splitMode === 'moments')
  /** True when clips start with their moment's most striking line. */
  const opensCold = computed(() => forMoments.value && coldOpen.value)
  /** True when something is chosen for the part shown in the preview. */
  const partHasTemplate = computed(() => {
    if (part.value === 'captions') return captions.value.template !== 'none'
    if (part.value === 'outro') return outro.value !== 'none'
    return intro.value !== 'none' || opensCold.value
  })

  let loadedForSource: string | null = null
  let saveTimer: ReturnType<typeof setTimeout> | undefined
  let previewTimer: ReturnType<typeof setTimeout> | undefined
  /** Counts preview changes, so answers for an older one are ignored. */
  let generation = 0
  /** True while the backend may still be rendering for us. */
  let rendering = false
  let stopFollowing: (() => void) | null = null

  /** The current choices in the shape the backend stores. */
  function snapshot(sourceId: string): StyleData {
    return {
      sourceId,
      intro: intro.value,
      outro: outro.value,
      introText: introText.value,
      outroText: outroText.value,
      captions: { ...captions.value },
      aiHook: aiHook.value,
      coldOpen: coldOpen.value,
    }
  }

  /**
   * Saves right away.
   * @returns true when the backend has the style; false when it refused (see `saveError`).
   */
  async function saveNow(): Promise<boolean> {
    clearTimeout(saveTimer)
    const current = source.value
    if (!current || !loaded.value) return false
    try {
      await saveStyle(snapshot(current.id))
      saveError.value = null
      return true
    } catch (caught) {
      saveError.value = toStyleErrorCode(caught)
      return false
    }
  }

  /** Saves after a short pause. */
  function changed(): void {
    clearTimeout(saveTimer)
    saveTimer = setTimeout(() => void saveNow(), SAVE_DELAY_MS)
  }

  /** Puts "no style" back and forgets the preview (a new video starts clean). */
  function reset(): void {
    intro.value = 'none'
    outro.value = 'none'
    introText.value = ''
    outroText.value = ''
    captions.value = { ...DEFAULT_CAPTION_SETTINGS }
    aiHook.value = true
    coldOpen.value = false
    part.value = 'intro'
    saveError.value = null
    previewSrc.value = null
    previewPhase.value = 'idle'
  }

  /** Loads what the backend saved for the video `sourceId`, or starts without a style. */
  async function load(sourceId: string): Promise<void> {
    loaded.value = false
    reset()
    loadedForSource = sourceId
    try {
      const saved = await fetchStyle()
      await appSettings.load()
      if (loadedForSource !== sourceId) return
      if (!saved || saved.sourceId !== sourceId) {
        captions.value = { ...captions.value, language: appSettings.myLanguage }
      }
      if (saved && saved.sourceId === sourceId) {
        intro.value = saved.intro
        outro.value = saved.outro
        introText.value = saved.introText
        outroText.value = saved.outroText
        captions.value = saved.captions
        aiHook.value = saved.aiHook
        coldOpen.value = saved.coldOpen
        part.value = partToShow(
          'intro',
          saved.intro,
          saved.outro,
          saved.captions.template,
          saved.coldOpen,
        )
      }
    } catch (caught) {
      if (loadedForSource !== sourceId) return
      saveError.value = toStyleErrorCode(caught)
    }
    loaded.value = true
  }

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

  /** What of the captions changes the picture: their look and their lines. */
  function captionLook(): unknown {
    const { template, position, size, highlight } = captions.value
    if (template === 'none') return null
    // While captions are being written the preview is not restarted for every finished clip.
    const lines = captionStore.writing ? 'writing' : captionStore.revision
    return [template, position, size, highlight, lines]
  }

  /**
   * Everything the preview picture depends on, as one string, or `null` when nothing should be
   * rendered. Only the shown end of the style counts: typing an outro text does not restart an
   * intro preview.
   */
  const previewKey = computed(() => {
    const current = source.value
    if (!previewing.value || !current || !loaded.value) return null
    if (!clipSettings.loaded || !clipSettings.isValid) return null
    const ends = {
      intro: [intro.value, introText.value, aiHook.value, opensCold.value],
      outro: [outro.value, outroText.value],
      captions: null,
    }
    return JSON.stringify([
      current.id,
      part.value,
      ends[part.value],
      captionLook(),
      // The first moment's hook line is drawn by "Hook text".
      forMoments.value ? momentsStore.picked[0]?.hook : null,
      clipSettings.clips[0],
      clipSettings.clips.length,
      clipSettings.outputMode,
      clipSettings.cropPosition,
      attempt.value,
    ])
  })

  /** Tells the backend to stop rendering; a failure only means the render finishes unused. */
  function cancelOnServer(): void {
    cancelPreview().catch((caught: unknown) => console.warn('Preview not cancelled', caught))
  }

  /** Forgets the pending and the running preview. */
  function stopPreview(): void {
    generation += 1
    clearTimeout(previewTimer)
    stopFollowing?.()
    stopFollowing = null
    if (rendering) cancelOnServer()
    rendering = false
  }

  /** Applies one state of the running preview. */
  function onPreviewState(state: PreviewState): void {
    if (state.status === 'waiting' || state.status === 'rendering') {
      previewPhase.value = state.status === 'waiting' ? 'waiting' : 'preparing'
      return
    }
    rendering = false
    if (state.status === 'ready') previewSrc.value = previewFileUrl(state.id)
    previewPhase.value = state.status === 'failed' ? 'failed' : 'idle'
  }

  /** Asks for the preview of the current choices and follows it. */
  async function render(mine: number): Promise<void> {
    const current = source.value
    if (!current) return
    rendering = true
    try {
      const state = await startPreview(part.value, snapshot(current.id), sampleText)
      if (mine !== generation) {
        // Changed while the request was on its way; a newer render replaces this one anyway.
        if (!rendering) cancelOnServer()
        return
      }
      stopFollowing = followPreview(
        state.id,
        (next) => {
          if (mine === generation) onPreviewState(next)
        },
        () => {
          if (mine !== generation) return
          rendering = false
          previewPhase.value = 'failed'
        },
      )
    } catch (caught) {
      console.warn('Preview not started', caught)
      if (mine !== generation) return
      rendering = false
      previewPhase.value = 'failed'
    }
  }

  watch(previewKey, (key) => {
    stopPreview()
    if (key === null) {
      previewPhase.value = 'idle'
      return
    }
    if (!partHasTemplate.value) {
      previewSrc.value = null
      previewPhase.value = 'idle'
      return
    }
    previewPhase.value = 'preparing'
    const mine = generation
    previewTimer = setTimeout(() => void render(mine), PREVIEW_DELAY_MS)
  })

  /** Shows the preview of `preferred`, or of what is chosen when it has nothing. */
  function show(preferred: PreviewPart): void {
    part.value = partToShow(
      preferred,
      intro.value,
      outro.value,
      captions.value.template,
      opensCold.value,
    )
  }

  /** Chooses the intro and shows its preview. */
  function setIntro(template: IntroTemplate): void {
    intro.value = template
    show('intro')
    changed()
  }

  /** Chooses the outro and shows its preview. */
  function setOutro(template: OutroTemplate): void {
    outro.value = template
    show('outro')
    changed()
  }

  /** Types the intro text. */
  function setIntroText(text: string): void {
    introText.value = limitText(text)
    show('intro')
    changed()
  }

  /** Types the outro text. */
  function setOutroText(text: string): void {
    outroText.value = limitText(text)
    show('outro')
    changed()
  }

  /** Changes caption choices; a change of their look shows the caption preview. */
  function setCaptions(change: Partial<CaptionSettingsData>): void {
    captions.value = { ...captions.value, ...change }
    const look = ['template', 'position', 'size', 'highlight'].some((key) => key in change)
    if (look) show('captions')
    changed()
  }

  /** Shows each moment's own hook line; switching it on chooses "Hook text". */
  function setAiHook(on: boolean): void {
    aiHook.value = on
    if (on) intro.value = 'hook_text'
    show('intro')
    changed()
  }

  /** Plays the most striking line of each moment first. */
  function setColdOpen(on: boolean): void {
    coldOpen.value = on
    show('intro')
    changed()
  }

  /** Switches the preview to another part of the clip. */
  function showPart(next: PreviewPart): void {
    part.value = next
  }

  /** Renders the preview again after it failed. */
  function retryPreview(): void {
    attempt.value += 1
  }

  /**
   * Called when the Style screen opens.
   * @param captionSample the words the caption preview shows while there are no captions
   */
  function openPreview(captionSample: string): void {
    sampleText = captionSample
    previewing.value = true
  }

  /** Called when the Style screen closes: a running render is cancelled. */
  function closePreview(): void {
    previewing.value = false
  }

  return {
    intro,
    outro,
    introText,
    outroText,
    captions,
    aiHook,
    coldOpen,
    part,
    loaded,
    saveError,
    previewSrc,
    previewPhase,
    partHasTemplate,
    setIntro,
    setOutro,
    setIntroText,
    setOutroText,
    setCaptions,
    setAiHook,
    setColdOpen,
    showPart,
    retryPreview,
    openPreview,
    closePreview,
    saveNow,
  }
})
