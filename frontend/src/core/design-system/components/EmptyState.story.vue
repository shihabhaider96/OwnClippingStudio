<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import EmptyState from './EmptyState.vue'
import PrimaryButton from './PrimaryButton.vue'
</script>

<template>
  <Story title="Design system/EmptyState">
    <Variant title="Default"
      ><ThemePair
        ><EmptyState
          title="No clips yet"
          description="Your finished clips will appear here." /></ThemePair
    ></Variant>
    <Variant title="With action"
      ><ThemePair
        ><EmptyState title="No clips yet" description="Choose a video to get started."
          ><PrimaryButton>Choose video</PrimaryButton></EmptyState
        ></ThemePair
      ></Variant
    >
  </Story>
</template>
