<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { SOURCE_ERROR_CODES } from '../sourceStore'
import SourceErrorState from './SourceErrorState.vue'
</script>

<template>
  <Story title="Features/Source/SourceErrorState">
    <Variant v-for="code in SOURCE_ERROR_CODES" :key="code" :title="code">
      <ThemePair>
        <SourceErrorState :code="code" detail="ERROR: example technical message" />
      </ThemePair>
    </Variant>
    <Variant title="ytdlp_outdated (updating)">
      <ThemePair><SourceErrorState code="ytdlp_outdated" detail="" updating /></ThemePair>
    </Variant>
  </Story>
</template>
