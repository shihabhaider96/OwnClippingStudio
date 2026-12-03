<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import SecondaryButton from './SecondaryButton.vue'
import SectionHeader from './SectionHeader.vue'
</script>

<template>
  <Story title="Design system/SectionHeader">
    <Variant title="Title only"
      ><ThemePair><SectionHeader title="Clip length" /></ThemePair
    ></Variant>
    <Variant title="With description"
      ><ThemePair
        ><SectionHeader
          title="Clip length"
          description="How long each clip should be." /></ThemePair
    ></Variant>
    <Variant title="With action">
      <ThemePair>
        <SectionHeader title="Clips" description="Ready to download." :level="3"
          ><SecondaryButton>Open folder</SecondaryButton></SectionHeader
        >
      </ThemePair>
    </Variant>
  </Story>
</template>
