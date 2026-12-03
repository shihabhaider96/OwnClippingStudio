<script setup lang="ts">
import { ref } from 'vue'
import ThemePair from '../story/ThemePair.vue'
import SecondaryButton from './SecondaryButton.vue'
import VideoPlayerDialog from './VideoPlayerDialog.vue'
import VideoPlayerPanel from './VideoPlayerPanel.vue'

const open = ref(false)
</script>

<template>
  <Story title="Design system/VideoPlayerDialog">
    <!-- A native modal uses the top layer, so the light/dark variants draw the panel inline. -->
    <Variant title="Panel with a video (light and dark)">
      <ThemePair>
        <VideoPlayerPanel
          title-id="story-player-title"
          title="Clip 2"
          src="data:video/mp4;base64,"
          close-label="Close"
        />
      </ThemePair>
    </Variant>
    <Variant title="Panel without a video (loading)">
      <ThemePair>
        <VideoPlayerPanel
          title-id="story-player-empty"
          title="Clip 2"
          :src="null"
          close-label="Close"
        />
      </ThemePair>
    </Variant>
    <Variant title="Interactive (real modal)">
      <SecondaryButton @click="open = true">Play</SecondaryButton>
      <VideoPlayerDialog
        :open="open"
        title="Clip 2"
        src="data:video/mp4;base64,"
        close-label="Close"
        @close="open = false"
      />
    </Variant>
  </Story>
</template>
