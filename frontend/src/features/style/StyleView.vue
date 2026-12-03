<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import type { IntroTemplate, OutroTemplate } from '@/core/api/styleClient'
import AppCard from '@/core/design-system/components/AppCard.vue'
import EmptyState from '@/core/design-system/components/EmptyState.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import { useClipSettingsStore } from '@/features/clip-settings/clipSettingsStore'
import { useJobStore } from '@/features/results/jobStore'
import { useStartErrorText } from '@/features/results/useStartErrorText'
import StepScreen from '@/features/shell/StepScreen.vue'
import { useSourceStore } from '@/features/source/sourceStore'
import StylePreviewPanel from './components/StylePreviewPanel.vue'
import TemplateSection, { type TemplateText } from './components/TemplateSection.vue'
import { useStyleStore } from './styleStore'
import { INTRO_TEMPLATES, MAX_TEXT_LENGTH, OUTRO_TEMPLATES, textTemplate } from './templates'

const { t } = useI18n()
const sourceStore = useSourceStore()
const clipSettings = useClipSettingsStore()
const jobStore = useJobStore()
const store = useStyleStore()
const startErrorText = useStartErrorText()

onMounted(() => store.openPreview())
onUnmounted(() => store.closePreview())

const hasVideo = computed(() => sourceStore.source?.isClippable === true)
const ready = computed(() => hasVideo.value && store.loaded && clipSettings.isValid)

/** The cards of both sections, with their texts. */
const introOptions = computed(() =>
  INTRO_TEMPLATES.map((value) => ({
    value,
    title: t(`style.intro.templates.${value}.title`),
    description: t(`style.intro.templates.${value}.description`),
  })),
)
const outroOptions = computed(() =>
  OUTRO_TEMPLATES.map((value) => ({
    value,
    title: t(`style.outro.templates.${value}.title`),
    description: t(`style.outro.templates.${value}.description`),
  })),
)

/** The text field of a template, or `null` when it has no text. */
function textField(template: IntroTemplate | OutroTemplate, value: string): TemplateText | null {
  const kind = textTemplate(template)
  if (!kind) return null
  const helper = kind === 'part_teaser' ? 'style.teaserHelper' : 'style.textHelper'
  return {
    label: t(`style.fields.${kind}`),
    value,
    placeholder: t(`style.defaults.${kind}`),
    hint: t(helper, { count: Array.from(value).length, max: MAX_TEXT_LENGTH }),
    maxLength: MAX_TEXT_LENGTH,
  }
}

/** One line that says what "Create" will do. */
const summary = computed(() => {
  if (store.intro === 'none' && store.outro === 'none') return t('style.summary.none')
  return t('style.summary.chosen', {
    intro: t(`style.intro.templates.${store.intro}.title`),
    outro: t(`style.outro.templates.${store.outro}.title`),
  })
})

/** Saves the style, then starts the job; the screen is left only when both worked. */
async function create(): Promise<boolean> {
  return (await store.saveNow()) && (await jobStore.start())
}
</script>

<template>
  <StepScreen
    :primary-label="
      t('style.create', { count: clipSettings.clips.length }, clipSettings.clips.length)
    "
    :primary-disabled="!ready"
    next-step="results"
    :before-next="create"
  >
    <template #settings>
      <EmptyState
        v-if="!hasVideo"
        :title="t('style.empty.title')"
        :description="t('style.empty.description')"
      />
      <template v-else>
        <SectionHeader :title="t('style.title')" :description="t('style.description')" />
        <AppCard>
          <TemplateSection
            :title="t('style.intro.title')"
            :description="t('style.intro.description')"
            :options="introOptions"
            :selected="store.intro"
            :text="textField(store.intro, store.introText)"
            :disabled="!store.loaded"
            @select="store.setIntro($event)"
            @text="store.setIntroText($event)"
          />
        </AppCard>
        <AppCard>
          <TemplateSection
            :title="t('style.outro.title')"
            :description="t('style.outro.description')"
            :options="outroOptions"
            :selected="store.outro"
            :text="textField(store.outro, store.outroText)"
            :disabled="!store.loaded"
            @select="store.setOutro($event)"
            @text="store.setOutroText($event)"
          />
        </AppCard>
        <InfoHint v-if="startErrorText" tone="error">
          {{ t('style.startErrors.title') }} {{ startErrorText }}
        </InfoHint>
        <InfoHint v-if="store.saveError" tone="error">
          {{ t('style.errors.saveTitle') }} {{ t(`style.errors.${store.saveError}`) }}
        </InfoHint>
        <p class="style-view__summary" role="status">{{ summary }}</p>
      </template>
    </template>
    <template #preview>
      <StylePreviewPanel
        v-if="hasVideo"
        :part="store.part"
        :src="store.previewSrc"
        :phase="store.previewPhase"
        :has-template="store.partHasTemplate"
        :vertical="clipSettings.outputMode !== 'original'"
        :follows="clipSettings.outputMode === 'follow_person'"
        @part="store.showPart($event)"
        @retry="store.retryPreview()"
      />
      <EmptyState v-else :title="t('preview.title')" :description="t('preview.description')" />
    </template>
  </StepScreen>
</template>

<style scoped>
.style-view__summary {
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  background: var(--color-primary-soft);
  font-weight: var(--font-weight-semibold);
}
</style>
