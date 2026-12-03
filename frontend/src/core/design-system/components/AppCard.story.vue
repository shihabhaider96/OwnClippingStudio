<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import AppCard from './AppCard.vue'
</script>

<template>
  <Story title="Design system/AppCard">
    <Variant title="Default"
      ><ThemePair
        ><AppCard><p>Card content</p></AppCard></ThemePair
      ></Variant
    >
    <Variant title="Elevated"
      ><ThemePair
        ><AppCard elevated><p>Card content</p></AppCard></ThemePair
      ></Variant
    >
  </Story>
</template>
