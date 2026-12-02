<script setup lang="ts">
import AppShell from './AppShell.vue'
import PrimaryButton from './PrimaryButton.vue'
</script>

<template>
  <Story title="Design system/AppShell" :layout="{ type: 'single', iframe: true }">
    <Variant title="Default">
      <AppShell>
        <template #top>Top bar</template>
        <p>Content</p>
        <template #actions><PrimaryButton>Continue</PrimaryButton></template>
      </AppShell>
    </Variant>
  </Story>
</template>
