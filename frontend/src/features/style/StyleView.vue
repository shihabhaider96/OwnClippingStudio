<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import type { IntroTemplate, OutroTemplate } from '@/core/api/styleClient'
import AppCard from '@/core/design-system/components/AppCard.vue'
import ConfirmDialog from '@/core/design-system/components/ConfirmDialog.vue'
import EmptyState from '@/core/design-system/components/EmptyState.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import SummaryNote from '@/core/design-system/components/SummaryNote.vue'
import { useCaptionStore } from '@/features/captions/captionStore'
import CaptionEditorDialog from '@/features/captions/components/CaptionEditorDialog.vue'
import CaptionSection from '@/features/captions/components/CaptionSection.vue'
import { useClipSettingsStore } from '@/features/clip-settings/clipSettingsStore'
import MomentHooksSection from '@/features/moments/components/MomentHooksSection.vue'
import { useMomentsStore } from '@/features/moments/momentsStore'
import { useJobStore } from '@/features/results/jobStore'
import { useStartErrorText } from '@/features/results/useStartErrorText'
import StepScreen from '@/features/shell/StepScreen.vue'
import { useSourceStore } from '@/features/source/sourceStore'
import { STEP_PATHS } from '@/router/steps'
import StylePreviewPanel from './components/StylePreviewPanel.vue'
import TemplateSection, { type TemplateText } from './components/TemplateSection.vue'
import { useStyleStore } from './styleStore'
import { INTRO_TEMPLATES, MAX_TEXT_LENGTH, OUTRO_TEMPLATES, textTemplate } from './templates'

const { t } = useI18n()
const router = useRouter()
const captions = useCaptionStore()
const sourceStore = useSourceStore()
const clipSettings = useClipSettingsStore()
const jobStore = useJobStore()
const moments = useMomentsStore()
const store = useStyleStore()
const startErrorText = useStartErrorText()

onMounted(() => {
  store.openPreview(t('captions.sample'))
  captions.open()
})
onUnmounted(() => {
  store.closePreview()
  captions.close()
})

/** True while the caption editor is open. */
const editing = ref(false)
/** True while "No captions yet" asks how to go on. */
const asking = ref(false)

const forMoments = computed(() => clipSettings.splitMode === 'moments')
/** "AI hook text" counts only while the intro that shows it is chosen. */
const aiHookOn = computed(() => store.aiHook && store.intro === 'hook_text')
/** The typed intro text is replaced by each moment's own line. */
const introText = computed(() =>
  forMoments.value && aiHookOn.value ? null : textField(store.intro, store.introText),
)

const captionsOn = computed(() => store.captions.template !== 'none')
/** The clips cannot be made while their captions are still being written. */
const waiting = computed(() => captionsOn.value && captions.writing)

const hasVideo = computed(() => sourceStore.source?.isClippable === true)
const settled = computed(() => hasVideo.value && store.loaded && clipSettings.isValid)

const ready = computed(() => settled.value && !waiting.value)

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
  if (waiting.value) return t('style.summary.waiting')
  if (store.intro === 'none' && store.outro === 'none' && !captionsOn.value) {
    return t('style.summary.none')
  }
  const style = t('style.summary.chosen', {
    intro: t(`style.intro.templates.${store.intro}.title`),
    outro: t(`style.outro.templates.${store.outro}.title`),
  })
  if (!captionsOn.value) return style
  return t('style.summary.captions', {
    style,
    captions: t(`captions.templates.${store.captions.template}.title`),
  })
})

/** Saves the style (with the chosen language), then starts writing the captions. */
async function generate(): Promise<void> {
  if (await store.saveNow()) await captions.generate()
}

/** Opens the editor; typed captions first need a set of lines for the current clips. */
async function openEditor(): Promise<void> {
  if (store.captions.source === 'own' && !(await captions.startOwn())) return
  editing.value = true
}

/** Saves the style, then starts the job. */
async function startJob(): Promise<boolean> {
  return (await store.saveNow()) && (await jobStore.start())
}

/**
 * "Create": when captions are on but there is nothing to show, ask first. The screen is left
 * only when the job was started.
 */
async function create(): Promise<boolean> {
  if (captionsOn.value && (!captions.usable || captions.lineCount === 0)) {
    asking.value = true
    return false
  }
  return startJob()
}

/** The person chose to create the clips although there are no captions to show. */
async function createWithoutCaptions(): Promise<void> {
  asking.value = false
  if (await startJob()) await router.push(STEP_PATHS.results)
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
            :text="introText"
            :disabled="!store.loaded"
            @select="store.setIntro($event)"
            @text="store.setIntroText($event)"
          />
          <MomentHooksSection
            v-if="forMoments"
            :ai-hook="aiHookOn"
            :cold-open="store.coldOpen"
            :hooks="moments.picked"
            :disabled="!store.loaded"
            @ai-hook="store.setAiHook($event)"
            @cold-open="store.setColdOpen($event)"
            @hook="(id, hook) => moments.change(id, { hook })"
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
        <AppCard>
          <CaptionSection
            :settings="store.captions"
            :captions="captions.data"
            :error="editing ? null : captions.error"
            :disabled="!settled"
            @change="store.setCaptions($event)"
            @generate="generate"
            @cancel="captions.cancel()"
            @edit="openEditor"
          />
        </AppCard>
        <InfoHint v-if="startErrorText" tone="error">
          {{ t('style.startErrors.title') }} {{ startErrorText }}
        </InfoHint>
        <InfoHint v-if="store.saveError" tone="error">
          {{ t('style.errors.saveTitle') }} {{ t(`style.errors.${store.saveError}`) }}
        </InfoHint>
        <SummaryNote>{{ summary }}</SummaryNote>
        <CaptionEditorDialog
          :open="editing"
          :clips="captions.data?.clips ?? []"
          :error="captions.error"
          :save="captions.edit"
          :hide-bad-words="captions.data?.hideBadWords"
          :uncensor="captions.uncensor"
          @close="editing = false"
        />
        <ConfirmDialog
          v-if="asking"
          :open="asking"
          :title="t('captions.missingDialog.title')"
          :message="t('captions.missingDialog.message')"
          :confirm-label="t('captions.missingDialog.confirm')"
          :cancel-label="t('captions.missingDialog.cancel')"
          @confirm="createWithoutCaptions"
          @cancel="asking = false"
        />
      </template>
    </template>
    <template #preview>
      <StylePreviewPanel
        v-if="hasVideo"
        :part="store.part"
        :src="store.previewSrc"
        :phase="store.previewPhase"
        :has-template="store.partHasTemplate"
        :captions="captionsOn"
        :vertical="clipSettings.outputMode !== 'original'"
        :follows="clipSettings.outputMode === 'follow_person'"
        @part="store.showPart($event)"
        @retry="store.retryPreview()"
      />
      <EmptyState v-else :title="t('preview.title')" :description="t('preview.description')" />
    </template>
  </StepScreen>
</template>
