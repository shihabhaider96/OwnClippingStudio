<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import AppShell from '@/core/design-system/components/AppShell.vue'
import PrimaryButton from '@/core/design-system/components/PrimaryButton.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import StepIndicator from '@/core/design-system/components/StepIndicator.vue'
import ThemeToggle from '@/core/design-system/components/ThemeToggle.vue'
import { useThemeStore } from '@/core/theme/themeStore'
import BackendStatus from '@/features/health/BackendStatus.vue'
import { useHealthStore } from '@/features/health/healthStore'
import { STEP_KEYS, STEP_PATHS, stepIndexOf } from '@/router/steps'

/**
 * Connects the stores and the router to AppShell for one step of the flow. Every view renders
 * this, so the top bar, the step indicator, Back and the single primary button sit in the same
 * place on every screen. Views only fill the `settings` and (optionally) `preview` slots.
 */
const props = defineProps<{
  /** Text of the one primary button; defaults to "Continue" ("Start over" on the last step). */
  primaryLabel?: string
  /** Disables the primary button until the step is complete. */
  primaryDisabled?: boolean
}>()

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const health = useHealthStore()
const theme = useThemeStore()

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
</script>

<template>
  <AppShell>
    <template #brand>{{ t('app.name') }}</template>
    <template #steps>
      <StepIndicator :steps="steps" :current-index="currentIndex" />
    </template>
    <template #tools>
      <BackendStatus :state="health.state" :missing-tools="health.missingTools" />
      <ThemeToggle :dark="theme.isDark" @toggle="theme.toggle()" />
    </template>
    <template #settings><slot name="settings" /></template>
    <template v-if="$slots.preview" #preview><slot name="preview" /></template>
    <template #actions>
      <SecondaryButton v-if="!isFirst" @click="goBack">{{ t('actions.back') }}</SecondaryButton>
      <PrimaryButton :disabled="primaryDisabled" @click="goNext">
        {{ props.primaryLabel ?? (isLast ? t('actions.startOver') : t('actions.continue')) }}
      </PrimaryButton>
    </template>
  </AppShell>
</template>
