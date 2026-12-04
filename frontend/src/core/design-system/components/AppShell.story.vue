<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import AppCard from './AppCard.vue'
import AppShell from './AppShell.vue'
import PrimaryButton from './PrimaryButton.vue'
import SectionHeader from './SectionHeader.vue'
import SecondaryButton from './SecondaryButton.vue'
import StepIndicator from './StepIndicator.vue'

const steps = [
  { key: 'source', label: 'Source' },
  { key: 'clips', label: 'Clips' },
  { key: 'style', label: 'Style' },
  { key: 'results', label: 'Results' },
]
</script>

<template>
  <Story title="Design system/AppShell" :layout="{ type: 'single', iframe: true }">
    <Variant title="Two columns (settings and preview)">
      <ThemePair>
        <AppShell heading="Clips">
          <template #brand>OwnClipping Studio</template>
          <template #steps><StepIndicator :steps="steps" :current-index="1" /></template>
          <template #settings>
            <AppCard
              ><SectionHeader title="Settings" description="Options live on the left."
            /></AppCard>
          </template>
          <template #preview>
            <AppCard elevated
              ><SectionHeader title="Preview" description="A large preview lives on the right."
            /></AppCard>
          </template>
          <template #actions>
            <SecondaryButton>Back</SecondaryButton>
            <PrimaryButton>Continue</PrimaryButton>
          </template>
        </AppShell>
      </ThemePair>
    </Variant>
    <Variant title="Single column">
      <ThemePair>
        <AppShell heading="Clips">
          <template #brand>OwnClipping Studio</template>
          <template #steps><StepIndicator :steps="steps" :current-index="3" /></template>
          <template #settings>
            <AppCard
              ><SectionHeader title="Results" description="No preview column on this screen."
            /></AppCard>
          </template>
          <template #actions><PrimaryButton>Start over</PrimaryButton></template>
        </AppShell>
      </ThemePair>
    </Variant>
  </Story>
</template>
