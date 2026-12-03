<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import IconButton from './IconButton.vue'

defineProps<{
  /** Whether the dark theme is showing right now. */
  dark: boolean
}>()

defineEmits<{
  /** Fired when the person asks for the other theme. */
  (e: 'toggle'): void
}>()

const { t } = useI18n()
</script>

<template>
  <IconButton :label="dark ? t('theme.toLight') : t('theme.toDark')" @click="$emit('toggle')">
    <svg v-if="dark" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
      <circle cx="12" cy="12" r="4" />
      <path
        d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"
      />
    </svg>
    <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
      <path d="M21 12.8A8.5 8.5 0 1 1 11.2 3 6.5 6.5 0 0 0 21 12.8z" />
    </svg>
  </IconButton>
</template>
