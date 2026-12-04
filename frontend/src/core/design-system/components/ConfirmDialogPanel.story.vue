<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import ConfirmDialogPanel from './ConfirmDialogPanel.vue'
</script>

<template>
  <Story title="Design system/ConfirmDialogPanel">
    <Variant title="Question">
      <ThemePair>
        <ConfirmDialogPanel
          title-id="ask-title"
          message-id="ask-message"
          title="No captions yet"
          message="Write the captions first, or create the clips without them."
          confirm-label="Create without captions"
          cancel-label="Write captions first"
        />
      </ThemePair>
    </Variant>
    <Variant title="Destructive">
      <ThemePair>
        <ConfirmDialogPanel
          title-id="delete-title"
          message-id="delete-message"
          title="Delete this clip?"
          message="The file is removed from your PC. This cannot be undone."
          confirm-label="Delete clip"
          cancel-label="Keep it"
          danger
        />
      </ThemePair>
    </Variant>
  </Story>
</template>
