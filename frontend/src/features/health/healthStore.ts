import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { fetchHealth, type HealthResponse } from '@/core/api/client'

/** Connection state of the backend as the UI sees it. */
export type BackendState = 'checking' | 'connected' | 'unreachable'

/** Single source of truth for backend connectivity and tool availability. */
export const useHealthStore = defineStore('health', () => {
  const state = ref<BackendState>('checking')
  const health = ref<HealthResponse | null>(null)

  /** Names of tools the backend could not find, for the "missing tools" hint. */
  const missingTools = computed(() =>
    Object.entries(health.value?.tools ?? {})
      .filter(([, tool]) => !tool.available)
      .map(([name]) => name),
  )

  /** Calls `/api/health` and updates state; a failure means the backend is not running. */
  async function refresh(): Promise<void> {
    try {
      health.value = await fetchHealth()
      state.value = 'connected'
    } catch {
      health.value = null
      state.value = 'unreachable'
    }
  }

  return { state, health, missingTools, refresh }
})
