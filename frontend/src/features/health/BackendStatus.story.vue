<script setup lang="ts">
import BackendStatus from './BackendStatus.vue'
</script>

<template>
  <Story title="Health/BackendStatus">
    <Variant title="Checking">
      <BackendStatus state="checking" :missing-tools="[]" />
    </Variant>
    <Variant title="Connected">
      <BackendStatus state="connected" :missing-tools="[]" />
    </Variant>
    <Variant title="Tools missing">
      <BackendStatus state="connected" :missing-tools="['ffmpeg', 'ffprobe']" />
    </Variant>
    <Variant title="Unreachable (error)">
      <BackendStatus state="unreachable" :missing-tools="[]" />
    </Variant>
  </Story>
</template>
