<script setup lang="ts">
import { reactive } from 'vue'
import { useI18n } from 'vue-i18n'
import SwitchField from '@/core/design-system/components/SwitchField.vue'
import TextField from '@/core/design-system/components/TextField.vue'
import { formatTime } from '@/core/utils/time'
import { MAX_TEXT_LENGTH } from '@/features/style/templates'

/** One picked moment and its hook line. */
export interface MomentHook {
  id: string
  startMs: number
  hook: string
}

const props = defineProps<{
  /** Each clip shows its own hook line. */
  aiHook: boolean
  /** The most striking line is played first. */
  coldOpen: boolean
  /** The picked moments in clip order. */
  hooks: MomentHook[]
  /** Disables every control. */
  disabled?: boolean
}>()

const emit = defineEmits<{
  /** "AI hook text" was switched. */
  (e: 'aiHook', on: boolean): void
  /** "Cold open" was switched. */
  (e: 'coldOpen', on: boolean): void
  /** A hook line was changed (sent when the field is left, not on every key). */
  (e: 'hook', id: string, text: string): void
}>()

const { t } = useI18n()

/** What is being typed, per moment, until it is sent. */
const drafts = reactive<Record<string, string>>({})

/** Sends the typed line of a moment, if it differs. */
function commit(item: MomentHook): void {
  const draft = drafts[item.id]
  delete drafts[item.id]
  if (draft !== undefined && draft !== item.hook) emit('hook', item.id, draft)
}

/** The label of one field: which clip, and where it lies in the video. */
function fieldLabel(item: MomentHook): string {
  const clip = props.hooks.indexOf(item) + 1
  return t('moments.hooks.field', { clip, time: formatTime(item.startMs / 1000) })
}
</script>

<template>
  <div class="moment-hooks">
    <SwitchField
      :model-value="aiHook"
      :label="t('moments.hooks.switch')"
      :hint="t('moments.hooks.switchHint')"
      :disabled="disabled"
      @update:model-value="emit('aiHook', $event)"
    />
    <template v-if="aiHook">
      <TextField
        v-for="item in hooks"
        :key="item.id"
        :model-value="drafts[item.id] ?? item.hook"
        :label="fieldLabel(item)"
        :maxlength="MAX_TEXT_LENGTH"
        :disabled="disabled"
        @update:model-value="drafts[item.id] = $event"
        @blur="commit(item)"
        @enter="commit(item)"
      />
    </template>
    <SwitchField
      :model-value="coldOpen"
      :label="t('moments.hooks.coldOpen')"
      :hint="t('moments.hooks.coldOpenHint')"
      :disabled="disabled"
      @update:model-value="emit('coldOpen', $event)"
    />
  </div>
</template>

<style scoped>
.moment-hooks {
  display: grid;
  gap: var(--space-4);
}
</style>
