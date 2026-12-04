<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import SettingsPanel from './SettingsPanel.vue'

const ytDlp = { available: true, version: '2026.11.23', path: null }
const deno = { available: true, version: '2.9.8', path: 'C:/deno.exe' }
const missing = { available: false, version: null, path: null }
const files = { temporaryBytes: 52_000_000, keptBytes: 1_400_000_000 }
const base = { ytDlp, deno, files, includeKept: false }
</script>

<template>
  <Story title="Features/Settings/SettingsPanel">
    <Variant title="Default">
      <ThemePair><SettingsPanel v-bind="base" /></ThemePair>
    </Variant>
    <Variant title="Nothing to clear">
      <ThemePair>
        <SettingsPanel v-bind="base" :files="{ temporaryBytes: 0, keptBytes: 0 }" />
      </ThemePair>
    </Variant>
    <Variant title="Updating (loading)">
      <ThemePair><SettingsPanel v-bind="base" updating /></ThemePair>
    </Variant>
    <Variant title="Clearing (loading)">
      <ThemePair><SettingsPanel v-bind="base" include-kept clearing /></ThemePair>
    </Variant>
    <Variant title="Done">
      <ThemePair>
        <SettingsPanel v-bind="base" updated-version="2026.12.01" :freed-bytes="52_000_000" />
      </ThemePair>
    </Variant>
    <Variant title="Deno missing">
      <ThemePair><SettingsPanel v-bind="base" :deno="missing" /></ThemePair>
    </Variant>
    <Variant title="Busy (error)">
      <ThemePair><SettingsPanel v-bind="base" update-error="busy" files-error="busy" /></ThemePair>
    </Variant>
    <Variant title="Backend not reachable (error)">
      <ThemePair>
        <SettingsPanel
          :yt-dlp="null"
          :deno="null"
          :files="null"
          :include-kept="false"
          files-error="backend_unreachable"
        />
      </ThemePair>
    </Variant>
  </Story>
</template>
