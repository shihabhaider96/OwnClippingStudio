<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import ClipRangeList from './ClipRangeList.vue'

/** `count` clips of 30 seconds. */
function clips(count: number) {
  return Array.from({ length: count }, (_, i) => ({ start: i * 30, end: i * 30 + 30 }))
}
</script>

<template>
  <Story title="Features/ClipSettings/ClipRangeList">
    <Variant title="Few clips"
      ><ThemePair><ClipRangeList :clips="clips(3)" :video-seconds="600" /></ThemePair
    ></Variant>
    <Variant title="Many clips (first 6 and N more)"
      ><ThemePair><ClipRangeList :clips="clips(12)" :video-seconds="900" /></ThemePair
    ></Variant>
    <Variant title="Last clip is shorter (warning)"
      ><ThemePair
        ><ClipRangeList
          :clips="clips(4)"
          :video-seconds="3700"
          :short-last-seconds="10" /></ThemePair
    ></Variant>
  </Story>
</template>
