<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import IconButton from '@/core/design-system/components/IconButton.vue'
import ModalDialog from '@/core/design-system/components/ModalDialog.vue'
import { useAppSettingsStore } from '@/features/app-settings/appSettingsStore'
import { useHealthStore } from '@/features/health/healthStore'
import FoldersSection from './components/FoldersSection.vue'
import GraphicsSection from './components/GraphicsSection.vue'
import PreferencesSection from './components/PreferencesSection.vue'
import SettingsPanel from './components/SettingsPanel.vue'
import { useSettingsStore } from './settingsStore'
import { useStorageStore } from './storageStore'

/** The gear in the top bar and the Settings panel it opens. */
const { t } = useI18n()
const health = useHealthStore()
const store = useSettingsStore()
const appSettings = useAppSettingsStore()
const storage = useStorageStore()

const open = ref(false)

/** Opens the panel with fresh numbers. */
function show(): void {
  open.value = true
  void store.open()
  void storage.open()
  void appSettings.load()
}

/** Closes the panel; a running folder move carries on without it. */
function hide(): void {
  open.value = false
  storage.close()
}
</script>

<template>
  <IconButton :label="t('settings.open')" aria-haspopup="dialog" @click="show">
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      aria-hidden="true"
    >
      <path d="M4 7h10M18 7h2M4 17h4M12 17h8" />
      <circle cx="16" cy="7" r="2" />
      <circle cx="10" cy="17" r="2" />
    </svg>
  </IconButton>
  <ModalDialog
    :open="open"
    :title="t('settings.title')"
    :close-label="t('settings.close')"
    @close="hide"
  >
    <PreferencesSection
      :my-language="appSettings.myLanguage"
      :hide-bad-words="appSettings.hideBadWords"
      :saving="appSettings.saving"
      :failed="appSettings.failed"
      @language="appSettings.setMyLanguage($event)"
      @hide-bad-words="appSettings.setHideBadWords($event)"
    />
    <FoldersSection
      :folders="storage.folders"
      :changing="storage.changing"
      :error="storage.foldersError"
      @choose="storage.choose($event)"
    />
    <GraphicsSection
      :graphics="storage.graphics"
      :error="storage.graphicsError"
      @use-gpu="storage.setUseGpu($event)"
    />
    <SettingsPanel
      :yt-dlp="health.health?.tools['yt-dlp'] ?? null"
      :deno="health.health?.tools.deno ?? null"
      :files="store.files"
      :include-kept="store.includeKept"
      :updating="store.updating"
      :clearing="store.clearing"
      :updated-version="store.updatedVersion"
      :freed-bytes="store.freedBytes"
      :update-error="store.updateError"
      :files-error="store.filesError"
      @update="store.update()"
      @clear="store.clear()"
      @include-kept="store.includeKept = $event"
    />
  </ModalDialog>
</template>
