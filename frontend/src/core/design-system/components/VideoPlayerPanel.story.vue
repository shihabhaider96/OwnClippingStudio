<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import VideoPlayerPanel from './VideoPlayerPanel.vue'
</script>

<template>
  <Story title="Design system/VideoPlayerPanel">
    <Variant title="With a video">
      <ThemePair>
        <VideoPlayerPanel
          title-id="player-title"
          title="Clip 2"
          src="/missing-demo.mp4"
          close-label="Close player"
        />
      </ThemePair>
    </Variant>
    <Variant title="Nothing to play">
      <ThemePair>
        <VideoPlayerPanel
          title-id="player-empty"
          title="Clip 2"
          :src="null"
          close-label="Close player"
        />
      </ThemePair>
    </Variant>
  </Story>
</template>
