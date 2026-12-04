<script setup lang="ts">
import AppCard from '@/core/design-system/components/AppCard.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import StepScreen from './StepScreen.vue'

/** A save that never finishes, so the busy primary button can be seen after a press. */
function never(): Promise<boolean> {
  return new Promise<boolean>(() => undefined)
}
</script>

<template>
  <Story title="Features/Shell/StepScreen">
    <Variant title="Default">
      <ThemePair>
        <StepScreen primary-label="Next: Choose clips">
          <template #settings>
            <AppCard><SectionHeader title="Settings" description="A step's content." /></AppCard>
          </template>
        </StepScreen>
      </ThemePair>
    </Variant>
    <Variant title="Primary button disabled">
      <ThemePair>
        <StepScreen primary-label="Next: Choose clips" primary-disabled>
          <template #settings>
            <AppCard><SectionHeader title="Settings" description="Nothing chosen yet." /></AppCard>
          </template>
        </StepScreen>
      </ThemePair>
    </Variant>
    <Variant title="Busy after a press (loading)">
      <ThemePair>
        <StepScreen primary-label="Press me" :before-next="never">
          <template #settings>
            <AppCard
              ><SectionHeader title="Settings" description="Saving takes a moment."
            /></AppCard>
          </template>
        </StepScreen>
      </ThemePair>
    </Variant>
  </Story>
</template>
