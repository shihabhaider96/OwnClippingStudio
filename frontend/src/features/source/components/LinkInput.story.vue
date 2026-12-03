<script setup lang="ts">
import { ref } from 'vue'
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import LinkInput from './LinkInput.vue'

const empty = ref('')
const filled = ref('https://www.youtube.com/watch?v=dQw4w9WgXcQ')
</script>

<template>
  <Story title="Features/Source/LinkInput">
    <Variant title="Empty">
      <ThemePair><LinkInput v-model="empty" /></ThemePair>
    </Variant>
    <Variant title="Filled">
      <ThemePair><LinkInput v-model="filled" /></ThemePair>
    </Variant>
    <Variant title="Disabled (reading)">
      <ThemePair><LinkInput v-model="filled" disabled /></ThemePair>
    </Variant>
  </Story>
</template>
