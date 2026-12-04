<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import BackendStatus from './BackendStatus.vue'
</script>

<template>
  <Story title="Health/BackendStatus">
    <Variant title="Checking">
      <ThemePair><BackendStatus state="checking" :missing-tools="[]" /></ThemePair>
    </Variant>
    <Variant title="Connected">
      <ThemePair><BackendStatus state="connected" :missing-tools="[]" /></ThemePair>
    </Variant>
    <Variant title="Tools missing">
      <ThemePair><BackendStatus state="connected" :missing-tools="['ffmpeg', 'deno']" /></ThemePair>
    </Variant>
    <Variant title="Unreachable (error)">
      <ThemePair><BackendStatus state="unreachable" :missing-tools="[]" /></ThemePair>
    </Variant>
  </Story>
</template>
