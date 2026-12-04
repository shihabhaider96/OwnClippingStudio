<script setup lang="ts">
import { ref } from 'vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { writtenCaptions } from '../captionFixtures'
import CaptionEditorDialog from './CaptionEditorDialog.vue'

/** Which theme's copy of the dialog is open. */
const open = ref<string | null>(null)

/** Stories change nothing; the change just "works". */
const save = () => Promise.resolve(true)
</script>

<template>
  <Story title="Features/Captions/CaptionEditorDialog">
    <Variant title="Open from a button">
      <ThemePair v-slot="{ theme }">
        <SecondaryButton @click="open = theme">Open editor</SecondaryButton>
        <CaptionEditorDialog
          :open="open === theme"
          :clips="writtenCaptions.clips"
          :save="save"
          @close="open = null"
        />
      </ThemePair>
    </Variant>
  </Story>
</template>
