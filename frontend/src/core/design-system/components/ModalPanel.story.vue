<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import InfoHint from './InfoHint.vue'
import ModalPanel from './ModalPanel.vue'
import SecondaryButton from './SecondaryButton.vue'
</script>

<template>
  <Story title="Design system/ModalPanel">
    <Variant title="With content">
      <ThemePair>
        <ModalPanel title-id="demo-title" title="Settings" close-label="Close settings">
          <p>Anything can go here.</p>
          <SecondaryButton>Do it</SecondaryButton>
        </ModalPanel>
      </ThemePair>
    </Variant>
    <Variant title="With an error">
      <ThemePair>
        <ModalPanel title-id="demo-error" title="Settings" close-label="Close settings">
          <InfoHint tone="error">That did not work.</InfoHint>
        </ModalPanel>
      </ThemePair>
    </Variant>
  </Story>
</template>
