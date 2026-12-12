import type { CaptionsData } from '@/core/api/captionClient'

/** Captions of a video that has none yet, for tests and stories. */
export const noCaptions: CaptionsData = {
  status: 'idle',
  error: null,
  progress: null,
  revision: 0,
  exists: false,
  outdated: false,
  readyModels: ['fast'],
  quality: 'fast',
  clips: [],
  hideBadWords: true,
}

/** Written captions of two clips, one line in Urdu. */
export const writtenCaptions: CaptionsData = {
  ...noCaptions,
  status: 'done',
  revision: 3,
  exists: true,
  clips: [
    {
      clipNumber: 1,
      lengthMs: 30_000,
      lines: [
        { startMs: 0, endMs: 1_400, text: 'Welcome back to the channel.' },
        { startMs: 1_680, endMs: 3_740, text: 'یہ ہماری نئی ویڈیو ہے۔' },
      ],
      maskedWords: [],
    },
    {
      clipNumber: 2,
      lengthMs: 30_000,
      lines: [{ startMs: 500, endMs: 2_500, text: 'Thank you for watching.' }],
      maskedWords: [],
    },
  ],
}

/** Captions being written for the second of two clips. */
export const writingCaptions: CaptionsData = {
  ...writtenCaptions,
  status: 'running',
  progress: { stage: 'transcribing', clipNumber: 2, clipCount: 2, percent: 65 },
}

/** Captions written before the clips were changed. */
export const outdatedCaptions: CaptionsData = { ...writtenCaptions, outdated: true, clips: [] }

/** A clip nobody has written anything for. */
export const emptyClips: CaptionsData['clips'] = [
  { clipNumber: 1, lengthMs: 30_000, lines: [], maskedWords: [] },
]

/** One clip whose line has an offensive word: one masked, one shown on purpose. */
export const maskedClips: CaptionsData['clips'] = [
  {
    clipNumber: 1,
    lengthMs: 30_000,
    lines: [{ startMs: 0, endMs: 2_000, text: 'What the fuck, you bastard.' }],
    maskedWords: [
      { word: 'fuck', shown: 'f***', uncensored: false },
      { word: 'bastard', shown: 'b******', uncensored: true },
    ],
  },
]
