<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import OptionCard from './OptionCard.vue'
</script>

<template>
  <Story title="Design system/OptionCard">
    <Variant title="Default"
      ><ThemePair
        ><OptionCard
          title="Fit with blur"
          description="Keeps the whole picture on a blurred background." /></ThemePair
    ></Variant>
    <Variant title="Selected"
      ><ThemePair
        ><OptionCard
          selected
          title="Fit with blur"
          description="Keeps the whole picture on a blurred background." /></ThemePair
    ></Variant>
    <Variant title="Disabled"
      ><ThemePair
        ><OptionCard
          disabled
          title="Follow the person"
          description="Needs a face to be found in the video." /></ThemePair
    ></Variant>
  </Story>
</template>
