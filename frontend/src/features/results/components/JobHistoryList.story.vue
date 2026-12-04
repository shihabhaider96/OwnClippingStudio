<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import JobHistoryList from './JobHistoryList.vue'

const items = [
  { id: 'b', title: 'My Talk', detail: '4 Dec 2026, 14:20 · 5 of 5 clips', openLabel: 'Open b' },
  {
    id: 'a',
    title: 'A very long title of a three hour live stream that wraps onto a second line',
    detail: '3 Dec 2026, 09:05 · 2 of 10 clips',
    openLabel: 'Open a',
  },
]
</script>

<template>
  <Story title="Features/Results/JobHistoryList">
    <Variant title="Newest shown">
      <ThemePair>
        <JobHistoryList :items="items" current-id="b" open-text="Open clips" shown-text="Shown" />
      </ThemePair>
    </Variant>
    <Variant title="An older job shown">
      <ThemePair>
        <JobHistoryList :items="items" current-id="a" open-text="Open clips" shown-text="Shown" />
      </ThemePair>
    </Variant>
  </Story>
</template>
