<script setup lang="ts">
import { reactive } from 'vue'
import ThemePair from '../story/ThemePair.vue'
import ModalDialog from './ModalDialog.vue'
import SecondaryButton from './SecondaryButton.vue'

const open = reactive({ light: false, dark: false })
</script>

<template>
  <Story title="Design system/ModalDialog">
    <Variant title="Closed, opens on demand">
      <ThemePair v-slot="{ theme }">
        <SecondaryButton @click="open[theme] = true">Open the dialog</SecondaryButton>
        <ModalDialog
          :open="open[theme]"
          title="Settings"
          close-label="Close settings"
          @close="open[theme] = false"
        >
          <p>Press Escape or the cross to close.</p>
        </ModalDialog>
      </ThemePair>
    </Variant>
  </Story>
</template>
