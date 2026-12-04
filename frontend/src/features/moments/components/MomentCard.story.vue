<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { storyMoment, storySentences, tipMoment } from '../momentFixtures'
import MomentCard from './MomentCard.vue'
</script>

<template>
  <Story title="Features/Moments/MomentCard">
    <Variant title="Picked">
      <ThemePair>
        <MomentCard :moment="storyMoment" :video-seconds="3600" :sentences="[]" />
      </ThemePair>
    </Variant>
    <Variant title="Not picked">
      <ThemePair>
        <MomentCard :moment="tipMoment" :video-seconds="900" :sentences="[]" />
      </ThemePair>
    </Variant>
    <Variant title="Adjusting">
      <ThemePair>
        <MomentCard
          :moment="storyMoment"
          :video-seconds="3600"
          :sentences="storySentences"
          adjusting
        />
      </ThemePair>
    </Variant>
    <Variant title="Disabled">
      <ThemePair>
        <MomentCard :moment="storyMoment" :video-seconds="3600" :sentences="[]" disabled />
      </ThemePair>
    </Variant>
  </Story>
</template>
