<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import InfoHint from './InfoHint.vue'
</script>

<template>
  <Story title="Design system/InfoHint">
    <Variant title="Info"
      ><ThemePair
        ><InfoHint>Only use videos you own or have permission to use.</InfoHint></ThemePair
      ></Variant
    >
    <Variant title="Success"
      ><ThemePair
        ><InfoHint tone="success"
          >There is enough free disk space for this job.</InfoHint
        ></ThemePair
      ></Variant
    >
    <Variant title="Warning"
      ><ThemePair
        ><InfoHint tone="warning">Free disk space is getting low.</InfoHint></ThemePair
      ></Variant
    >
    <Variant title="Error"
      ><ThemePair
        ><InfoHint tone="error"
          >Not enough free disk space. Delete old clips and try again.</InfoHint
        ></ThemePair
      ></Variant
    >
  </Story>
</template>
