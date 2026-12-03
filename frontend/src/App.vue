<script setup lang="ts">
import { onMounted } from 'vue'
import { useThemeStore } from '@/core/theme/themeStore'
import { useHealthStore } from '@/features/health/healthStore'
import { useSourceStore } from '@/features/source/sourceStore'

const health = useHealthStore()
const theme = useThemeStore()
const source = useSourceStore()

onMounted(() => {
  theme.init()
  void health.refresh()
  void source.restore()
})
</script>

<template>
  <RouterView />
</template>
