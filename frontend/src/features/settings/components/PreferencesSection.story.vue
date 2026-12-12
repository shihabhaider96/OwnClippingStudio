<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import PreferencesSection from './PreferencesSection.vue'
</script>

<template>
  <Story title="Features/Settings/PreferencesSection">
    <Variant title="Default">
      <ThemePair><PreferencesSection my-language="auto" hide-bad-words /></ThemePair>
    </Variant>
    <Variant title="Urdu, bad words shown">
      <ThemePair>
        <PreferencesSection my-language="ur" :hide-bad-words="false" />
      </ThemePair>
    </Variant>
    <Variant title="Saving">
      <ThemePair><PreferencesSection my-language="hi" hide-bad-words saving /></ThemePair>
    </Variant>
    <Variant title="Error">
      <ThemePair><PreferencesSection my-language="auto" hide-bad-words failed /></ThemePair>
    </Variant>
  </Story>
</template>
