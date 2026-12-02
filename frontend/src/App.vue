<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import AppShell from '@/core/design-system/components/AppShell.vue'
import PrimaryButton from '@/core/design-system/components/PrimaryButton.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import StepIndicator from '@/core/design-system/components/StepIndicator.vue'
import BackendStatus from '@/features/health/BackendStatus.vue'
import { useHealthStore } from '@/features/health/healthStore'
import { STEP_KEYS, STEP_PATHS, stepIndexOf } from '@/router/steps'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const health = useHealthStore()

const steps = computed(() => STEP_KEYS.map((key) => ({ key, label: t(`steps.${key}`) })))
const currentIndex = computed(() => stepIndexOf(route.name))
const isFirst = computed(() => currentIndex.value === 0)
const isLast = computed(() => currentIndex.value === STEP_KEYS.length - 1)

/** Moves one step forward; on the last step the primary button restarts the flow. */
function goNext(): void {
  const target = isLast.value ? STEP_KEYS[0] : STEP_KEYS[currentIndex.value + 1]
  void router.push(STEP_PATHS[target])
}

/** Moves one step back. */
function goBack(): void {
  void router.push(STEP_PATHS[STEP_KEYS[currentIndex.value - 1]])
}

onMounted(() => {
  void health.refresh()
})
</script>

<template>
  <AppShell>
    <template #top>
      <strong>{{ t('app.name') }}</strong>
      <StepIndicator :steps="steps" :current-index="currentIndex" />
      <BackendStatus :state="health.state" :missing-tools="health.missingTools" />
    </template>
    <RouterView />
    <template #actions>
      <SecondaryButton v-if="!isFirst" @click="goBack">{{ t('actions.back') }}</SecondaryButton>
      <PrimaryButton @click="goNext">
        {{ isLast ? t('actions.startOver') : t('actions.continue') }}
      </PrimaryButton>
    </template>
  </AppShell>
</template>
