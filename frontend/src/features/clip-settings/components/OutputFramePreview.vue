<script setup lang="ts">
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import AppCard from '@/core/design-system/components/AppCard.vue'
import InfoHint from '@/core/design-system/components/InfoHint.vue'
import LoadingState from '@/core/design-system/components/LoadingState.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'

const props = defineProps<{
  /** Address of the still (a JPEG made by the backend), or `null` while there is nothing to show. */
  src: string | null
  /** Describes the picture for screen readers, e.g. "Still of the first clip, Fit with blur". */
  alt: string
  /** When the picture was taken, e.g. "0:01:30". */
  timeLabel: string
  /** True for a 9:16 mode; the original mode keeps the video's own shape. */
  vertical: boolean
}>()

const { t } = useI18n()

type FrameState = 'loading' | 'ready' | 'failed'
const state = ref<FrameState>('loading')

// A new address means a new picture is on its way.
watch(
  () => props.src,
  () => {
    state.value = 'loading'
  },
)
</script>

<template>
  <AppCard elevated class="frame-preview">
    <SectionHeader :title="t('clipSettings.frame.title')" />
    <div class="frame-preview__stage" :class="{ 'frame-preview__stage--vertical': vertical }">
      <img
        v-if="src"
        :key="src"
        class="frame-preview__image"
        :class="{ 'frame-preview__image--hidden': state !== 'ready' }"
        :src="src"
        :alt="alt"
        @load="state = 'ready'"
        @error="state = 'failed'"
      />
      <LoadingState
        v-if="state === 'loading'"
        class="frame-preview__loading"
        :label="t('clipSettings.frame.loading')"
      />
    </div>
    <InfoHint v-if="state === 'failed'" tone="warning">{{
      t('clipSettings.frame.failed')
    }}</InfoHint>
    <p v-else class="frame-preview__time">
      {{ t('clipSettings.frame.atTime', { time: timeLabel }) }}
    </p>
  </AppCard>
</template>

<style scoped>
.frame-preview {
  display: grid;
  justify-items: center;
  gap: var(--space-3);
}

.frame-preview__stage {
  position: relative;
  display: grid;
  place-items: center;
  width: 100%;
  min-height: var(--size-thumbnail-sm);
}

.frame-preview__stage--vertical {
  width: min(100%, var(--size-frame-vertical));
  aspect-ratio: 9 / 16;
  overflow: hidden;
  border-radius: var(--radius-md);
  background: var(--color-surface-muted);
}

.frame-preview__image {
  width: 100%;
  height: 100%;
  border-radius: var(--radius-md);
  object-fit: contain;
}

.frame-preview__image--hidden {
  position: absolute;
  opacity: 0;
}

.frame-preview__loading {
  position: absolute;
}

.frame-preview__time {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
