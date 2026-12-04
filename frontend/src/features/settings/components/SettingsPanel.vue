<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ToolStatus } from '@/core/api/client'
import type { TemporaryFilesData } from '@/core/api/maintenanceClient'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import LoadingState from '@/core/design-system/components/LoadingState.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import SwitchField from '@/core/design-system/components/SwitchField.vue'
import { formatBytes } from '@/core/utils/bytes'
import type { SettingsPanelErrorCode } from '../settingsStore'

const props = defineProps<{
  /** The installed yt-dlp, or `null` while unknown. */
  ytDlp: ToolStatus | null
  /** Deno, which yt-dlp needs for YouTube, or `null` while unknown. */
  deno: ToolStatus | null
  /** Space that can be freed, or `null` while it is read. */
  files: TemporaryFilesData | null
  /** Whether kept downloads are deleted too. */
  includeKept: boolean
  /** True while yt-dlp is being updated. */
  updating?: boolean
  /** True while files are being deleted. */
  clearing?: boolean
  /** Version installed by the last update. */
  updatedVersion?: string | null
  /** Bytes freed by the last clean-up. */
  freedBytes?: number | null
  /** Why the update failed. */
  updateError?: SettingsPanelErrorCode | null
  /** Why reading or deleting files failed. */
  filesError?: SettingsPanelErrorCode | null
}>()

const emit = defineEmits<{
  /** "Update yt-dlp". */
  (e: 'update'): void
  /** "Clear temporary files". */
  (e: 'clear'): void
  /** The "also delete kept downloads" switch changed. */
  (e: 'include-kept', value: boolean): void
}>()

const { t } = useI18n()

/** Version line of one tool. */
function versionText(tool: ToolStatus | null): string {
  if (!tool) return t('settings.checking')
  return tool.available ? t('settings.version', { version: tool.version }) : t('settings.missing')
}

/** What pressing the clean-up button would free. */
const freeable = computed(() => {
  if (!props.files) return 0
  return props.files.temporaryBytes + (props.includeKept ? props.files.keptBytes : 0)
})
</script>

<template>
  <div class="settings-panel">
    <section class="settings-panel__group">
      <SectionHeader
        :level="3"
        :title="t('settings.ytDlp.title')"
        :description="t('settings.ytDlp.description')"
      />
      <p>{{ versionText(ytDlp) }}</p>
      <InfoHint v-if="deno && !deno.available" tone="warning">
        {{ t('settings.ytDlp.denoMissing') }}
      </InfoHint>
      <p v-else class="settings-panel__muted">
        {{ t('settings.ytDlp.deno', { status: versionText(deno) }) }}
      </p>
      <LoadingState v-if="updating" :label="t('settings.ytDlp.updating')" />
      <SecondaryButton v-else :disabled="clearing" @click="emit('update')">
        {{ t('settings.ytDlp.update') }}
      </SecondaryButton>
      <InfoHint v-if="updatedVersion" tone="success">
        {{ t('settings.ytDlp.updated', { version: updatedVersion }) }}
      </InfoHint>
      <InfoHint v-if="updateError" tone="error">
        {{ t(`settings.errors.${updateError}`) }}
      </InfoHint>
    </section>
    <section class="settings-panel__group">
      <SectionHeader
        :level="3"
        :title="t('settings.files.title')"
        :description="t('settings.files.description')"
      />
      <template v-if="files">
        <p>{{ t('settings.files.size', { size: formatBytes(files.temporaryBytes) }) }}</p>
        <SwitchField
          v-if="files.keptBytes > 0"
          :model-value="includeKept"
          :label="t('settings.files.kept', { size: formatBytes(files.keptBytes) })"
          :hint="t('settings.files.keptHint')"
          :disabled="clearing"
          @update:model-value="emit('include-kept', $event)"
        />
      </template>
      <LoadingState v-if="clearing" :label="t('settings.files.clearing')" />
      <SecondaryButton v-else :disabled="updating || freeable === 0" @click="emit('clear')">
        {{ t('settings.files.clear', { size: formatBytes(freeable) }) }}
      </SecondaryButton>
      <InfoHint v-if="freedBytes !== null && freedBytes !== undefined" tone="success">
        {{ t('settings.files.freed', { size: formatBytes(freedBytes) }) }}
      </InfoHint>
      <InfoHint v-if="filesError" tone="error">{{ t(`settings.errors.${filesError}`) }}</InfoHint>
    </section>
  </div>
</template>

<style scoped>
.settings-panel {
  display: grid;
  gap: var(--space-6);
}

.settings-panel__group {
  display: grid;
  justify-items: start;
  gap: var(--space-3);
}

.settings-panel__muted {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
