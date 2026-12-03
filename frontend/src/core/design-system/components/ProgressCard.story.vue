<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import SecondaryButton from './SecondaryButton.vue'
import ProgressCard from './ProgressCard.vue'
</script>

<template>
  <Story title="Design system/ProgressCard">
    <Variant title="Running">
      <ThemePair
        ><ProgressCard title="Clip 3 of 10" status-label="Cutting video… 45%" :percent="45"
          ><SecondaryButton>Cancel</SecondaryButton></ProgressCard
        ></ThemePair
      >
    </Variant>
    <Variant title="Waiting (indeterminate)"
      ><ThemePair
        ><ProgressCard title="Clip 4 of 10" status-label="Waiting…" :percent="null" /></ThemePair
    ></Variant>
    <Variant title="Done"
      ><ThemePair
        ><ProgressCard
          title="Clip 1 of 10"
          status-label="Done"
          :percent="100"
          status="done" /></ThemePair
    ></Variant>
    <Variant title="Error"
      ><ThemePair
        ><ProgressCard
          title="Clip 2 of 10"
          status-label="Failed"
          :percent="30"
          status="error" /></ThemePair
    ></Variant>
  </Story>
</template>
