<script setup lang="ts">
import { MOMENT_CATEGORIES } from '@/core/api/momentClient'
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import CategoryTag from './CategoryTag.vue'
</script>

<template>
  <Story title="Features/Moments/CategoryTag">
    <Variant v-for="category in MOMENT_CATEGORIES" :key="category" :title="category">
      <ThemePair><CategoryTag :category="category" /></ThemePair>
    </Variant>
  </Story>
</template>
