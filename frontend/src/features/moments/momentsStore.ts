import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import type { CaptionLanguage, CaptionQuality } from '@/core/api/captionClient'
import { ApiError, BACKEND_UNREACHABLE } from '@/core/api/client'
import type { ClipRangeData } from '@/core/api/clipSettingsClient'
import {
  cancelSearch,
  changeMoment,
  fetchMoments,
  fetchSentences,
  findMoments,
  followSearch,
  isSearching,
  selectMoments,
  showMoreMoments,
  type Moment,
  type MomentCategory,
  type MomentChange,
  type MomentSentence,
  type MomentsData,
} from '@/core/api/momentClient'
import { useAppSettingsStore } from '@/features/app-settings/appSettingsStore'
import { useSourceStore } from '@/features/source/sourceStore'
import { recommendsBetter } from './momentText'

/** Reasons a moment request failed that the screen has a text for. */
export const MOMENT_ERROR_CODES = [
  'no_source',
  'moments_running',
  'moment_not_found',
  'download_consent_needed',
  'not_enough_space',
  'bad_moment_range',
  'unknown',
  BACKEND_UNREACHABLE,
] as const

/** Union of the moment request error codes. */
export type MomentErrorCode = (typeof MOMENT_ERROR_CODES)[number]

/** Turns anything thrown by a moment request into a known code. */
function toMomentErrorCode(error: unknown): MomentErrorCode {
  const code = error instanceof ApiError ? error.code : null
  return MOMENT_ERROR_CODES.find((known) => known === code) ?? 'unknown'
}

/** A request for the preview player to play one moment; `token` makes repeats distinct. */
export interface PlayRequest {
  seconds: number
  endSeconds: number
  token: number
}

/**
 * Single source of truth for the moments of the current video. The backend owns the list and the
 * search; this store shows them, follows a running search and sends the changes one at a time.
 * Nothing is asked until a screen needs it (`ensureLoaded`).
 */
export const useMomentsStore = defineStore('moments', () => {
  const sourceStore = useSourceStore()
  const appSettings = useAppSettingsStore()

  const data = ref<MomentsData | null>(null)
  /** The choices shown on the screen; a search starts with them. */
  const language = ref<CaptionLanguage>('auto')
  const quality = ref<CaptionQuality>('fast')
  const error = ref<MomentErrorCode | null>(null)
  /** True while the question "download the models?" is open. */
  const asking = ref(false)
  /** True while a search is being started. */
  const starting = ref(false)
  /** The category whose cards are shown, or `all`. */
  const filter = ref<MomentCategory | 'all'>('all')
  const sentences = ref<MomentSentence[]>([])
  const playing = ref<PlayRequest | null>(null)

  const searching = computed(() => data.value !== null && isSearching(data.value.status))
  const moments = computed<Moment[]>(() => (searching.value ? [] : (data.value?.moments ?? [])))
  /** The ticked moments in the order they happen: the clips "Next" makes. */
  const picked = computed(() =>
    moments.value.filter((moment) => moment.selected).sort((a, b) => a.startMs - b.startMs),
  )
  const clips = computed<ClipRangeData[]>(() =>
    picked.value.map((moment) => ({ start: moment.startMs / 1000, end: moment.endMs / 1000 })),
  )
  /** The categories that occur in the list. */
  const categories = computed(() => [...new Set(moments.value.map((moment) => moment.category))])
  const shown = computed(() =>
    filter.value === 'all'
      ? moments.value
      : moments.value.filter((moment) => moment.category === filter.value),
  )
  /** How many moments reach the score limit (the others are only possible ones). */
  const strongCount = computed(() => moments.value.filter((moment) => !moment.lowConfidence).length)
  const revision = computed(() => data.value?.revision ?? 0)

  let stopFollowing: (() => void) | null = null
  let loadedForSource: string | null = null
  /** Counts videos, so answers for an older one are ignored. */
  let generation = 0
  /** The changes still on their way, so they reach the backend in order. */
  let queue: Promise<unknown> = Promise.resolve()
  let playCounter = 0
  /** True when the open download question belongs to a "Search again". */
  let askedFresh = false

  /** Closes the progress stream; the search itself keeps running in the backend. */
  function unfollow(): void {
    stopFollowing?.()
    stopFollowing = null
  }

  /** Shows new moments and follows the search while one is running. */
  function apply(next: MomentsData): void {
    data.value = next
    if (!isSearching(next.status)) {
      unfollow()
      return
    }
    if (stopFollowing) return
    stopFollowing = followSearch(
      (update) => {
        data.value = update
        if (!isSearching(update.status)) stopFollowing = null
      },
      () => {
        stopFollowing = null
        error.value = BACKEND_UNREACHABLE
      },
    )
  }

  /**
   * Runs one request after the ones before it and shows its answer.
   * @returns true when it worked; otherwise `error` says why.
   */
  function send(request: () => Promise<MomentsData>): Promise<boolean> {
    const mine = generation
    const run = queue.then(async () => {
      if (mine !== generation) return false
      try {
        const next = await request()
        if (mine !== generation) return false
        error.value = null
        apply(next)
        return true
      } catch (caught) {
        if (mine === generation) error.value = toMomentErrorCode(caught)
        return false
      }
    })
    queue = run
    return run
  }

  /** Resolves once every change has reached the backend. */
  async function settled(): Promise<void> {
    await queue
  }

  /** A video never searched starts with "My videos are usually in" (when that is not Auto). */
  async function preferredLanguage(backendChoice: CaptionLanguage): Promise<CaptionLanguage> {
    await appSettings.load()
    return appSettings.myLanguage === 'auto' ? backendChoice : appSettings.myLanguage
  }

  /** Loads the moments of the current video once. */
  async function ensureLoaded(): Promise<void> {
    const current = sourceStore.source
    if (!current?.isClippable || loadedForSource === current.id) return
    loadedForSource = current.id
    const loaded = await send(() => fetchMoments())
    const now = data.value
    if (!loaded || !now) {
      loadedForSource = null
      return
    }
    language.value = now.status === null ? await preferredLanguage(now.language) : now.language
    quality.value = now.quality
    // A new search of an Urdu or Hindi video starts with the better speech model.
    if (now.status === null && language.value !== now.language) {
      await choose({ language: language.value })
    } else if (now.status === null && recommendsBetter(now.language) && now.quality !== 'better') {
      await choose({ quality: 'better' })
    }
  }

  watch(
    () => sourceStore.source?.id ?? null,
    () => {
      generation += 1
      loadedForSource = null
      unfollow()
      data.value = null
      error.value = null
      asking.value = false
      filter.value = 'all'
      sentences.value = []
      playing.value = null
      language.value = 'auto'
      quality.value = 'fast'
    },
  )

  /**
   * Changes the language or the speech model and asks what a search would then cost. Choosing
   * Urdu or Hindi preselects the better model.
   */
  function choose(change: {
    language?: CaptionLanguage
    quality?: CaptionQuality
  }): Promise<boolean> {
    if (change.language) {
      language.value = change.language
      if (recommendsBetter(change.language)) quality.value = 'better'
    }
    if (change.quality) quality.value = change.quality
    const asked = [language.value, quality.value] as const
    return send(() => fetchMoments(...asked))
  }

  /** "Find moments": asks first when models have to be downloaded. */
  async function find(allowDownload = false, fresh = false): Promise<void> {
    if (!allowDownload && (data.value?.downloads.length ?? 0) > 0) {
      askedFresh = fresh
      asking.value = true
      return
    }
    asking.value = false
    starting.value = true
    sentences.value = []
    filter.value = 'all'
    try {
      const asked = [language.value, quality.value] as const
      await send(() => findMoments(...asked, allowDownload, fresh))
    } finally {
      starting.value = false
    }
  }

  /** "Search again": new moments on purpose (a plain search gives the same ones as before). */
  function searchAgain(allowDownload = false): Promise<void> {
    return find(allowDownload, true)
  }

  /** The person agreed to the download: the search the question was about starts. */
  function confirmDownload(): Promise<void> {
    return find(true, askedFresh)
  }

  /** Lowers or restores the score limit of the list ("Show more moments"). */
  function showMore(enabled: boolean): Promise<boolean> {
    return send(() => showMoreMoments(enabled))
  }

  /** The person does not want the download. */
  function declineDownload(): void {
    asking.value = false
  }

  /** Stops the search. */
  function cancel(): Promise<boolean> {
    unfollow()
    return send(cancelSearch)
  }

  /** Ticks or unticks one moment. */
  function toggle(id: string, selected: boolean): Promise<boolean> {
    return send(() => changeMoment(id, { selected }))
  }

  /** Ticks or unticks every moment that is shown. */
  function selectShown(selected: boolean): Promise<boolean> {
    const ids = filter.value === 'all' ? null : shown.value.map((moment) => moment.id)
    return send(() => selectMoments(ids, selected))
  }

  /** Moves a moment to other sentences or changes its hook line. */
  function change(id: string, next: MomentChange): Promise<boolean> {
    return send(() => changeMoment(id, next))
  }

  /** Loads the sentences "Adjust" snaps to (once per search). */
  async function loadSentences(): Promise<void> {
    if (sentences.value.length > 0) return
    const mine = generation
    try {
      const found = await fetchSentences()
      if (mine === generation) sentences.value = found
    } catch (caught) {
      if (mine === generation) error.value = toMomentErrorCode(caught)
    }
  }

  /** Asks the preview player to jump to a moment and play it. */
  function play(moment: Pick<Moment, 'startMs' | 'endMs'>): void {
    playCounter += 1
    playing.value = {
      seconds: moment.startMs / 1000,
      endSeconds: moment.endMs / 1000,
      token: playCounter,
    }
  }

  /** Shows the cards of one category, or all of them. */
  function showCategory(category: MomentCategory | 'all'): void {
    filter.value = category
  }

  return {
    data,
    language,
    quality,
    error,
    asking,
    starting,
    filter,
    sentences,
    playing,
    searching,
    moments,
    picked,
    clips,
    categories,
    shown,
    strongCount,
    revision,
    ensureLoaded,
    settled,
    choose,
    find,
    searchAgain,
    confirmDownload,
    showMore,
    declineDownload,
    cancel,
    toggle,
    selectShown,
    change,
    loadSentences,
    play,
    showCategory,
  }
})
