<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import OutputFormatPanel from './OutputFormatPanel.vue'
</script>

<template>
  <Story title="Features/ClipSettings/OutputFormatPanel">
    <Variant title="Fit with blur (default)"
      ><ThemePair
        ><OutputFormatPanel
          mode="fit_blur"
          :crop-position="50"
          :vertical-source="false" /></ThemePair
    ></Variant>
    <Variant title="Center crop (with position slider)"
      ><ThemePair
        ><OutputFormatPanel
          mode="center_crop"
          :crop-position="30"
          :vertical-source="false" /></ThemePair
    ></Variant>
    <Variant title="Follow the person"
      ><ThemePair
        ><OutputFormatPanel
          mode="follow_person"
          :crop-position="50"
          :vertical-source="false" /></ThemePair
    ></Variant>
    <Variant title="Vertical source (vertical modes hidden)"
      ><ThemePair
        ><OutputFormatPanel
          mode="original"
          :crop-position="50"
          :vertical-source="true" /></ThemePair
    ></Variant>
  </Story>
</template>
