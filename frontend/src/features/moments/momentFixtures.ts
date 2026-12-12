import type { Moment, MomentSentence, MomentsData } from '@/core/api/momentClient'

/** One found moment. */
export const storyMoment: Moment = {
  id: 'm1',
  first: 4,
  last: 8,
  startMs: 62_000,
  endMs: 104_500,
  category: 'story',
  score: 86,
  title: 'The day the shop almost closed',
  hook: 'We had four days left',
  firstWords: 'So this is something I have never told anyone',
  selected: true,
  hasColdOpen: true,
  lowConfidence: false,
}

/** A second, unticked moment of another kind. */
export const tipMoment: Moment = {
  ...storyMoment,
  id: 'm2',
  first: 12,
  last: 15,
  startMs: 20_000,
  endMs: 41_000,
  category: 'tip',
  score: 64,
  title: 'Write the price first',
  hook: 'Do this before you quote',
  firstWords: 'Here is a small trick that saves me hours',
  selected: false,
}

/** Twenty sentences of eight seconds each, ten seconds apart. */
export const storySentences: MomentSentence[] = Array.from({ length: 20 }, (_, index) => ({
  index,
  startMs: index * 10_000,
  endMs: index * 10_000 + 8_000,
  text: `This is sentence number ${index + 1}.`,
}))

/** A video that was never searched; the models still have to be downloaded. */
export const unsearched: MomentsData = {
  status: null,
  error: null,
  progress: null,
  revision: 0,
  language: 'auto',
  quality: 'fast',
  spoken: null,
  moments: [],
  estimateSeconds: 1500,
  downloads: [
    { name: 'speech', sizeBytes: 148_000_000 },
    { name: 'language', sizeBytes: 2_590_430_368 },
  ],
  onCard: true,
  showMore: false,
}

/** A running search. */
export const searchingData: MomentsData = {
  ...unsearched,
  status: 'running',
  progress: { stage: 'listening', percent: 31.5 },
  revision: 1,
  downloads: [],
}

/** A finished search with two moments. */
export const foundData: MomentsData = {
  ...unsearched,
  status: 'done',
  revision: 2,
  spoken: 'en',
  moments: [storyMoment, tipMoment],
  downloads: [],
}

/** A weak moment, listed only because nothing was strong enough. */
export const possibleMoment: Moment = {
  ...tipMoment,
  id: 'm3',
  score: 41,
  selected: false,
  lowConfidence: true,
  title: 'A calm point about patience',
}
