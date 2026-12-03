<script setup lang="ts">
import { ref } from 'vue'
import ThemePair from '../story/ThemePair.vue'
import ConfirmDialog from './ConfirmDialog.vue'
import ConfirmDialogPanel from './ConfirmDialogPanel.vue'
import SecondaryButton from './SecondaryButton.vue'

const open = ref(false)
</script>

<template>
  <Story title="Design system/ConfirmDialog">
    <!--
      A native modal opens in the browser's top layer, so only one can show at a time. These
      variants therefore draw the dialog panel inline (the same component the real dialog
      contains) so both themes and both kinds are visible at once.
    -->
    <Variant title="Default (panel, light and dark)">
      <ThemePair>
        <ConfirmDialogPanel
          title-id="story-default-title"
          message-id="story-default-message"
          title="Cancel this job?"
          message="Clips that are already finished are kept."
          confirm-label="Cancel job"
          cancel-label="Keep going"
        />
      </ThemePair>
    </Variant>
    <Variant title="Destructive (panel, light and dark)">
      <ThemePair>
        <ConfirmDialogPanel
          danger
          title-id="story-danger-title"
          message-id="story-danger-message"
          title="Delete this clip?"
          message="The file is removed from your PC. This cannot be undone."
          confirm-label="Delete clip"
          cancel-label="Keep it"
        />
      </ThemePair>
    </Variant>
    <Variant title="Interactive (real modal, follows the Histoire theme)">
      <SecondaryButton @click="open = true">Open dialog</SecondaryButton>
      <ConfirmDialog
        :open="open"
        danger
        title="Delete this clip?"
        message="The file is removed from your PC. This cannot be undone."
        confirm-label="Delete clip"
        cancel-label="Keep it"
        @confirm="open = false"
        @cancel="open = false"
      />
    </Variant>
  </Story>
</template>
