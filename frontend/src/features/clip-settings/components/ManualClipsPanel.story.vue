<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import ManualClipsPanel from './ManualClipsPanel.vue'

const clips = [
  { start: 0, end: 30 },
  { start: 95, end: 140 },
]
</script>

<template>
  <Story title="Features/ClipSettings/ManualClipsPanel">
    <Variant title="No clips yet"
      ><ThemePair
        ><ManualClipsPanel
          :clips="[]"
          :total-seconds="600"
          :selected-index="null"
          :errors="[]" /></ThemePair
    ></Variant>
    <Variant title="Clips, none selected"
      ><ThemePair
        ><ManualClipsPanel
          :clips="clips"
          :total-seconds="600"
          :selected-index="null"
          :errors="[null, null]" /></ThemePair
    ></Variant>
    <Variant title="Editing a clip (timeline + h:mm:ss fields)"
      ><ThemePair
        ><ManualClipsPanel
          :clips="clips"
          :total-seconds="600"
          :selected-index="1"
          :errors="[null, null]" /></ThemePair
    ></Variant>
    <Variant title="Error (end before start)"
      ><ThemePair
        ><ManualClipsPanel
          :clips="[{ start: 0, end: 0 }]"
          :total-seconds="600"
          :selected-index="0"
          :errors="['clip_not_before_end']" /></ThemePair
    ></Variant>
  </Story>
</template>
