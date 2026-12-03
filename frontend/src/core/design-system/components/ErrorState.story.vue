<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import ErrorState from './ErrorState.vue'
import SecondaryButton from './SecondaryButton.vue'
</script>

<template>
  <Story title="Design system/ErrorState">
    <Variant title="Default"
      ><ThemePair
        ><ErrorState
          title="Could not read the video"
          description="Check the link and your internet connection, then try again." /></ThemePair
    ></Variant>
    <Variant title="With retry"
      ><ThemePair
        ><ErrorState
          title="Could not read the video"
          description="Check the link and your internet connection, then try again."
          ><SecondaryButton>Try again</SecondaryButton></ErrorState
        ></ThemePair
      ></Variant
    >
  </Story>
</template>
