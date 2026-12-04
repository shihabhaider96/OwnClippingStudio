<script setup lang="ts">
import { nextTick, onMounted, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import { useThemeStore } from '@/core/theme/themeStore'
import { focusMainContent } from '@/core/utils/focus'
import { useOnTabVisible } from '@/core/utils/tabVisibility'
import { useHealthStore } from '@/features/health/healthStore'
import { useSourceStore } from '@/features/source/sourceStore'

const health = useHealthStore()
const theme = useThemeStore()
const source = useSourceStore()
const route = useRoute()
const { t } = useI18n()

onMounted(() => {
  theme.init()
  void health.refresh()
  void source.restore()
})

// Another tab may have changed the video meanwhile; this one must not show an old one.
useOnTabVisible(() => {
  void health.refresh()
  void source.sync()
})

// A new step names the browser tab and gets the focus, as a page load would.
watch(
  () => route.name,
  (name, previous) => {
    document.title = name
      ? t('app.documentTitle', { screen: t(`steps.${String(name)}`), app: t('app.name') })
      : t('app.name')
    if (previous) void nextTick(focusMainContent)
  },
  { immediate: true },
)
</script>

<template>
  <RouterView />
</template>
