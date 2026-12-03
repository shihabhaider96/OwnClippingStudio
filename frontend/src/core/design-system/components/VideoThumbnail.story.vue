<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import VideoThumbnail from './VideoThumbnail.vue'

const sample =
  'data:image/svg+xml;utf8,<svg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 16 9%27><rect width=%2716%27 height=%279%27 fill=%27%23818cf8%27/><circle cx=%278%27 cy=%274.5%27 r=%272%27 fill=%27%23ffffff%27/></svg>'
</script>

<template>
  <Story title="Design system/VideoThumbnail">
    <Variant title="With image"
      ><ThemePair
        ><VideoThumbnail :src="sample" alt="Sample video" :duration-seconds="5025" /></ThemePair
    ></Variant>
    <Variant title="Placeholder (no image)"
      ><ThemePair><VideoThumbnail alt="Sample video" /></ThemePair
    ></Variant>
    <Variant title="Image failed to load"
      ><ThemePair
        ><VideoThumbnail src="/missing.jpg" alt="Sample video" :duration-seconds="95" /></ThemePair
    ></Variant>
    <Variant title="Portrait"
      ><ThemePair
        ><div style="width: 8rem">
          <VideoThumbnail
            alt="Sample clip"
            orientation="portrait"
            :duration-seconds="30"
          /></div></ThemePair
    ></Variant>
  </Story>
</template>
