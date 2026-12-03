<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import ThemeToggle from './ThemeToggle.vue'
</script>

<template>
  <Story title="Design system/ThemeToggle">
    <Variant title="Light showing"
      ><ThemePair><ThemeToggle :dark="false" /></ThemePair
    ></Variant>
    <Variant title="Dark showing"
      ><ThemePair><ThemeToggle dark /></ThemePair
    ></Variant>
  </Story>
</template>
