<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import AutoSplitPanel from './AutoSplitPanel.vue'

const base = {
  totalSeconds: 3600,
  lengthSeconds: 30,
  customLength: false,
  lengthChips: [15, 30, 45, 60, 90],
  clipCount: 5,
  countChips: [2, 5, 10, 15, 20],
  maxClips: 100,
  startFrom: 0,
}
</script>

<template>
  <Story title="Features/ClipSettings/AutoSplitPanel">
    <Variant title="Default (30s, 5 clips)"
      ><ThemePair><AutoSplitPanel v-bind="base" /></ThemePair
    ></Variant>
    <Variant title="Custom length"
      ><ThemePair><AutoSplitPanel v-bind="base" custom-length :length-seconds="37" /></ThemePair
    ></Variant>
    <Variant title="Short video (long presets hidden)"
      ><ThemePair
        ><AutoSplitPanel
          v-bind="base"
          :total-seconds="100"
          :length-chips="[15, 30, 45, 60, 90]"
          :count-chips="[2]"
          :max-clips="4"
          :clip-count="4" /></ThemePair
    ></Variant>
    <Variant title="All clips chosen (Use all disabled)"
      ><ThemePair><AutoSplitPanel v-bind="base" :clip-count="100" /></ThemePair
    ></Variant>
  </Story>
</template>
