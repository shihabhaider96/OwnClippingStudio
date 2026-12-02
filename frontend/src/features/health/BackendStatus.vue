<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { BackendState } from './healthStore'

const props = defineProps<{
  /** Connection state of the backend. */
  state: BackendState
  /** Names of tools that were not found; shown only while connected. */
  missingTools: string[]
}>()

const { t } = useI18n()

/** The one-line message for the current state. */
const message = computed(() => {
  if (props.state === 'checking') return t('backend.checking')
  if (props.state === 'unreachable') return t('backend.unreachable')
  if (props.missingTools.length > 0) {
    return t('backend.toolsMissing', { tools: props.missingTools.join(', ') })
  }
  return t('backend.connected')
})

/** Problem states get the danger tone; everything else stays muted. */
const isProblem = computed(
  () =>
    props.state === 'unreachable' || (props.state === 'connected' && props.missingTools.length > 0),
)
</script>

<template>
  <p class="backend-status" :class="{ 'backend-status--problem': isProblem }" role="status">
    {{ message }}
  </p>
</template>

<style scoped>
.backend-status {
  font-size: var(--font-size-sm);
  color: var(--color-text-muted);
}

.backend-status--problem {
  color: var(--color-danger);
}
</style>
