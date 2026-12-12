<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import ImageChoice from './ImageChoice.vue'

const options = [1, 2, 3, 4].map((n) => ({ value: n - 1, label: `Picture ${n}`, src: '' }))
</script>

<template>
  <Story title="Design system/ImageChoice">
    <Variant title="Default"
      ><ThemePair><ImageChoice label="Picture" :options="options" :model-value="1" /></ThemePair
    ></Variant>
    <Variant title="Disabled"
      ><ThemePair
        ><ImageChoice label="Picture" :options="options" :model-value="0" disabled /></ThemePair
    ></Variant>
  </Story>
</template>
