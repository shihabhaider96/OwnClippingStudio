<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { foundData, searchingData, unsearched } from '../momentFixtures'
import MomentSearchPanel from './MomentSearchPanel.vue'
</script>

<template>
  <Story title="Features/Moments/MomentSearchPanel">
    <Variant title="Not searched yet">
      <ThemePair><MomentSearchPanel :data="unsearched" language="auto" quality="fast" /></ThemePair>
    </Variant>
    <Variant title="Urdu with the fast model (advice)">
      <ThemePair><MomentSearchPanel :data="unsearched" language="ur" quality="fast" /></ThemePair>
    </Variant>
    <Variant title="Loading">
      <ThemePair><MomentSearchPanel :data="null" language="auto" quality="fast" /></ThemePair>
    </Variant>
    <Variant title="Listening">
      <ThemePair>
        <MomentSearchPanel :data="searchingData" language="auto" quality="fast" />
      </ThemePair>
    </Variant>
    <Variant title="Done">
      <ThemePair><MomentSearchPanel :data="foundData" language="auto" quality="fast" /></ThemePair>
    </Variant>
    <Variant title="Failed (error)">
      <ThemePair>
        <MomentSearchPanel
          :data="{ ...unsearched, status: 'failed', error: 'model_failed' }"
          language="auto"
          quality="fast"
          error="not_enough_space"
        />
      </ThemePair>
    </Variant>
    <Variant title="Starting (disabled)">
      <ThemePair>
        <MomentSearchPanel :data="unsearched" language="auto" quality="fast" starting />
      </ThemePair>
    </Variant>
  </Story>
</template>
