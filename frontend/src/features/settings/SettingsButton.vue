<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import IconButton from '@/core/design-system/components/IconButton.vue'
import ModalDialog from '@/core/design-system/components/ModalDialog.vue'
import { useHealthStore } from '@/features/health/healthStore'
import SettingsPanel from './components/SettingsPanel.vue'
import { useSettingsStore } from './settingsStore'

/** The gear in the top bar and the Settings panel it opens. */
const { t } = useI18n()
const health = useHealthStore()
const store = useSettingsStore()

const open = ref(false)

/** Opens the panel with fresh numbers. */
function show(): void {
  open.value = true
  void store.open()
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
    @close="open = false"
  >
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
