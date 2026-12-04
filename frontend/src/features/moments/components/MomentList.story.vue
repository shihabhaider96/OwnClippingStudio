<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { storyMoment, tipMoment } from '../momentFixtures'
import MomentList from './MomentList.vue'

const moments = [storyMoment, tipMoment]
</script>

<template>
  <Story title="Features/Moments/MomentList">
    <Variant title="Default">
      <ThemePair>
        <MomentList
          :moments="moments"
          :categories="['story', 'tip']"
          filter="all"
          :total="2"
          :selected="1"
          :video-seconds="3600"
          :sentences="[]"
        />
      </ThemePair>
    </Variant>
    <Variant title="Disabled">
      <ThemePair>
        <MomentList
          :moments="moments"
          :categories="['story', 'tip']"
          filter="all"
          :total="2"
          :selected="1"
          :video-seconds="3600"
          :sentences="[]"
          disabled
        />
      </ThemePair>
    </Variant>
  </Story>
</template>
