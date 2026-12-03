<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import SuccessBanner from './SuccessBanner.vue'
</script>

<template>
  <Story title="Design system/SuccessBanner">
    <Variant title="With location"
      ><ThemePair
        ><SuccessBanner
          title="Your 4 clips are ready!"
          message="Saved in C:\Users\me\Videos\OwnClipping" /></ThemePair
    ></Variant>
    <Variant title="Title only"
      ><ThemePair><SuccessBanner title="Your 1 clip is ready!" /></ThemePair
    ></Variant>
  </Story>
</template>
