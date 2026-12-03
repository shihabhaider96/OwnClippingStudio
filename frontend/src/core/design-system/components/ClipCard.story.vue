<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import ClipCard from './ClipCard.vue'
import SecondaryButton from './SecondaryButton.vue'
import TextButton from './TextButton.vue'
</script>

<template>
  <Story title="Design system/ClipCard">
    <Variant title="Ready"
      ><ThemePair
        ><div style="max-width: 12rem">
          <ClipCard
            title="Clip 2"
            detail="0:00:30 – 0:01:00 · 12.4 MB"
            :duration-seconds="30"
            play-label="Play clip 2"
          >
            <TextButton>Download</TextButton><TextButton>Open folder</TextButton
            ><TextButton danger>Delete</TextButton>
          </ClipCard>
        </div></ThemePair
      ></Variant
    >
    <Variant title="Failed"
      ><ThemePair
        ><div style="max-width: 12rem">
          <ClipCard
            title="Clip 3"
            detail="0:01:00 – 0:01:30"
            state="failed"
            status-label="No internet connection."
            play-label="Play clip 3"
          >
            <SecondaryButton>Try again</SecondaryButton>
          </ClipCard>
        </div></ThemePair
      ></Variant
    >
    <Variant title="File missing"
      ><ThemePair
        ><div style="max-width: 12rem">
          <ClipCard
            title="Clip 4"
            state="missing"
            status-label="The file was moved or deleted."
            play-label="Play clip 4"
          /></div
      ></ThemePair>
    </Variant>
  </Story>
</template>
