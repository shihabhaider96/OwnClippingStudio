<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import OutputFramePreview from './OutputFramePreview.vue'

/** A small inline picture so the "ready" state works without a backend. */
const sample =
  'data:image/svg+xml;utf8,' +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="270" height="480"><rect width="270" height="480" fill="#6366f1"/><circle cx="135" cy="200" r="60" fill="#e0e7ff"/></svg>',
  )
</script>

<template>
  <Story title="Features/ClipSettings/OutputFramePreview">
    <Variant title="Ready (9:16 still)"
      ><ThemePair
        ><OutputFramePreview :src="sample" alt="Still" time-label="0:01:30" vertical /></ThemePair
    ></Variant>
    <Variant title="Loading (the picture is on its way)"
      ><ThemePair
        ><OutputFramePreview
          src="http://10.255.255.1/frame.jpg"
          alt="Still"
          time-label="0:01:30"
          vertical /></ThemePair
    ></Variant>
    <Variant title="Error (picture could not be made)"
      ><ThemePair
        ><OutputFramePreview
          src="/__story-missing__.jpg"
          alt="Still"
          time-label="0:01:30"
          vertical /></ThemePair
    ></Variant>
  </Story>
</template>
