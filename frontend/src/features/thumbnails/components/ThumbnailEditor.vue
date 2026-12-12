<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  MAX_THUMBNAIL_TEXT,
  THUMBNAIL_TEMPLATES,
  type ThumbnailData,
  type ThumbnailDesign,
} from '@/core/api/thumbnailClient'
import ChipSelector from '@/core/design-system/components/ChipSelector.vue'
import ImageChoice from '@/core/design-system/components/ImageChoice.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import LoadingState from '@/core/design-system/components/LoadingState.vue'
import SecondaryButton from '@/core/design-system/components/SecondaryButton.vue'
import TextField from '@/core/design-system/components/TextField.vue'

const props = defineProps<{
  /** The thumbnail as last drawn. */
  item: ThumbnailData
  /** The newest choice, which may not be drawn yet. */
  design: ThumbnailDesign
  /** Address of the finished picture, or `null` when there is none. */
  previewSrc: string | null
  /** Addresses of the offered frames. */
  frameSrcs: string[]
  /** True while a picture is being drawn. */
  saving?: boolean
  /** Friendly text of the last failure. */
  errorText?: string
}>()

const emit = defineEmits<{
  (e: 'edit', patch: Partial<ThumbnailDesign>): void
  /** The text field was left: draw now. */
  (e: 'commit'): void
  /** Look through the clip again. */
  (e: 'make'): void
  (e: 'download'): void
  (e: 'openFolder'): void
}>()

const { t } = useI18n()

const working = computed(() => props.item.status === 'waiting' || props.item.status === 'making')
const frames = computed(() =>
  props.frameSrcs.map((src, index) => ({
    value: index,
    label: t('thumbnails.frame', { number: index + 1 }),
    src,
  })),
)
const templates = computed(() =>
  THUMBNAIL_TEMPLATES.map((value) => ({ value, label: t(`thumbnails.templates.${value}.name`) })),
)
const words = computed(() => props.item.words.map((label, value) => ({ value, label })))
</script>

<template>
  <div class="thumbnail-editor">
    <LoadingState v-if="working" :label="t('thumbnails.making')" />
    <img
      v-else-if="previewSrc"
      class="thumbnail-editor__preview"
      :src="previewSrc"
      :alt="t('thumbnails.previewAlt', { number: item.position })"
    />
    <p v-if="saving" class="thumbnail-editor__saving" role="status">
      {{ t('thumbnails.updating') }}
    </p>
    <InfoHint v-if="errorText" tone="error">{{ errorText }}</InfoHint>
    <template v-if="!working && item.frameCount > 0">
      <ImageChoice
        :label="t('thumbnails.frames')"
        :options="frames"
        :model-value="design.frame"
        @update:model-value="emit('edit', { frame: $event })"
      />
      <ChipSelector
        :label="t('thumbnails.template')"
        :options="templates"
        :model-value="design.template"
        @update:model-value="emit('edit', { template: $event })"
      />
      <InfoHint>{{ t(`thumbnails.templates.${design.template}.hint`) }}</InfoHint>
      <TextField
        :label="t('thumbnails.text')"
        :hint="t('thumbnails.textHint')"
        :placeholder="item.defaultText"
        :maxlength="MAX_THUMBNAIL_TEXT"
        :model-value="design.text"
        @update:model-value="emit('edit', { text: $event })"
        @blur="emit('commit')"
        @enter="emit('commit')"
      />
      <ChipSelector
        v-if="words.length > 1"
        :label="t('thumbnails.highlight')"
        :options="words"
        :model-value="design.highlight ?? item.highlight ?? undefined"
        @update:model-value="emit('edit', { highlight: $event })"
      />
    </template>
    <div v-if="!working" class="thumbnail-editor__actions">
      <template v-if="previewSrc">
        <SecondaryButton @click="emit('download')">{{ t('thumbnails.download') }}</SecondaryButton>
        <SecondaryButton @click="emit('openFolder')">
          {{ t('results.card.openFolder') }}
        </SecondaryButton>
      </template>
      <SecondaryButton @click="emit('make')">
        {{ item.frameCount > 0 ? t('thumbnails.remake') : t('thumbnails.make') }}
      </SecondaryButton>
    </div>
  </div>
</template>

<style scoped>
.thumbnail-editor {
  display: grid;
  gap: var(--space-3);
}

.thumbnail-editor__preview {
  justify-self: center;
  inline-size: var(--size-thumbnail-preview);
  max-inline-size: 100%;
  aspect-ratio: 9 / 16;
  border-radius: var(--radius-md);
  background: var(--color-surface-muted);
}

.thumbnail-editor__saving {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
  text-align: center;
}

.thumbnail-editor__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
</style>
