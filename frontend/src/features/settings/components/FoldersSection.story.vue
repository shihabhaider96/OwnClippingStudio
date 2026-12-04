<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import { fallbackFolders, sampleFolders } from '../storageFixtures'
import FoldersSection from './FoldersSection.vue'

const moving = {
  ...sampleFolders,
  move: { status: 'moving' as const, percent: 42, target: 'E:\\Work', error: null },
}
const moved = {
  ...sampleFolders,
  move: { status: 'done' as const, percent: 100, target: 'E:\\Work', error: null },
}
</script>

<template>
  <Story title="Features/Settings/FoldersSection">
    <Variant title="Default">
      <ThemePair><FoldersSection :folders="sampleFolders" /></ThemePair>
    </Variant>
    <Variant title="Reading (loading)">
      <ThemePair><FoldersSection :folders="null" /></ThemePair>
    </Variant>
    <Variant title="Choosing (disabled)">
      <ThemePair><FoldersSection :folders="sampleFolders" changing="work" /></ThemePair>
    </Variant>
    <Variant title="Moving">
      <ThemePair><FoldersSection :folders="moving" /></ThemePair>
    </Variant>
    <Variant title="Moved">
      <ThemePair><FoldersSection :folders="moved" /></ThemePair>
    </Variant>
    <Variant title="Drive missing">
      <ThemePair><FoldersSection :folders="fallbackFolders" /></ThemePair>
    </Variant>
    <Variant title="Refused (error)">
      <ThemePair><FoldersSection :folders="sampleFolders" error="busy" /></ThemePair>
    </Variant>
  </Story>
</template>
