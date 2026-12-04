<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import SummaryNote from './SummaryNote.vue'
</script>

<template>
  <Story title="Design system/SummaryNote">
    <Variant title="What the next step will do">
      <ThemePair>
        <SummaryNote>5 clips of 0:00:30 each, Fit with blur</SummaryNote>
      </ThemePair>
    </Variant>
    <Variant title="Something is missing">
      <ThemePair>
        <SummaryNote>Add at least one clip to continue.</SummaryNote>
      </ThemePair>
    </Variant>
  </Story>
</template>
