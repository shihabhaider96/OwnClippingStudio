<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { MOMENT_CATEGORIES, type Moment, type MomentCategory } from '@/core/api/momentClient'
import type { MomentSentence } from '@/core/api/momentClient'
import ChipSelector from '@/core/design-system/components/ChipSelector.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import SwitchField from '@/core/design-system/components/SwitchField.vue'
import TextButton from '@/core/design-system/components/TextButton.vue'
import MomentCard from './MomentCard.vue'

const props = defineProps<{
  /** The cards to show (after the filter), best first. */
  moments: Moment[]
  /** The categories that occur in the whole list. */
  categories: MomentCategory[]
  /** The chosen filter chip. */
  filter: MomentCategory | 'all'
  /** How many moments the whole list has, and how many are ticked. */
  total: number
  selected: number
  /** Length of the whole video. */
  videoSeconds: number
  /** Sentences of the video, for "Adjust". */
  sentences: MomentSentence[]
  /** "Show more moments" is on (the score limit is lowered). */
  showMore?: boolean
  /** Disables every change. */
  disabled?: boolean
}>()

const emit = defineEmits<{
  /** A filter chip was chosen. */
  (e: 'filter', value: MomentCategory | 'all'): void
  /** "Select all" or "Select none" (of the shown cards). */
  (e: 'selectAll', selected: boolean): void
  /** One box was ticked or unticked. */
  (e: 'toggle', id: string, selected: boolean): void
  /** Play a range in the preview. */
  (e: 'play', range: { startMs: number; endMs: number }): void
  /** A card opens its adjuster, which needs the sentences. */
  (e: 'needSentences'): void
  /** "Show more moments" was switched. */
  (e: 'showMore', enabled: boolean): void
  /** A moment gets a new first and last sentence. */
  (e: 'apply', id: string, first: number, last: number): void
}>()

const { t } = useI18n()

/** The strong moments and, below them, the ones that are shown with less confidence. */
const strong = computed(() => props.moments.filter((moment) => !moment.lowConfidence))
const possible = computed(() => props.moments.filter((moment) => moment.lowConfidence))

/** The moment being adjusted, or `null`. */
const adjusting = ref<string | null>(null)

const chips = computed(() => [
  { value: 'all' as const, label: t('moments.list.all') },
  ...MOMENT_CATEGORIES.filter((category) => props.categories.includes(category)).map(
    (category) => ({ value: category, label: t(`moments.categories.${category}`) }),
  ),
])

/** Opens or closes the adjuster of one card. */
function adjust(id: string, open: boolean): void {
  adjusting.value = open ? id : null
  if (open) emit('needSentences')
}

/** Applies a new range and closes the adjuster. */
function apply(id: string, first: number, last: number): void {
  adjusting.value = null
  emit('apply', id, first, last)
}
</script>

<template>
  <div class="moment-list">
    <SectionHeader
      :level="3"
      :title="t('moments.list.title', { count: total }, total)"
      :description="t('moments.list.description', { count: selected }, selected)"
    />
    <ChipSelector
      v-if="categories.length > 1"
      :label="t('moments.list.filter')"
      :options="chips"
      :model-value="filter"
      @update:model-value="emit('filter', $event)"
    />
    <div class="moment-list__actions">
      <TextButton :disabled="disabled" @click="emit('selectAll', true)">
        {{ t('moments.list.selectAll') }}
      </TextButton>
      <TextButton :disabled="disabled" @click="emit('selectAll', false)">
        {{ t('moments.list.selectNone') }}
      </TextButton>
    </div>
    <ul v-if="strong.length > 0" class="moment-list__cards">
      <li v-for="moment in strong" :key="moment.id">
        <MomentCard
          :moment="moment"
          :video-seconds="videoSeconds"
          :sentences="sentences"
          :adjusting="adjusting === moment.id"
          :disabled="disabled"
          @toggle="emit('toggle', moment.id, $event)"
          @play="emit('play', $event)"
          @adjust="adjust(moment.id, $event)"
          @apply="(first, last) => apply(moment.id, first, last)"
        />
      </li>
    </ul>
    <section v-if="possible.length > 0" class="moment-list__possible">
      <SectionHeader
        :level="3"
        :title="t('moments.list.possibleTitle')"
        :description="t('moments.list.possibleDescription')"
      />
      <ul class="moment-list__cards">
        <li v-for="moment in possible" :key="moment.id">
          <MomentCard
            :moment="moment"
            :video-seconds="videoSeconds"
            :sentences="sentences"
            :adjusting="adjusting === moment.id"
            :disabled="disabled"
            @toggle="emit('toggle', moment.id, $event)"
            @play="emit('play', $event)"
            @adjust="adjust(moment.id, $event)"
            @apply="(first, last) => apply(moment.id, first, last)"
          />
        </li>
      </ul>
    </section>
    <SwitchField
      :model-value="showMore ?? false"
      :label="t('moments.list.showMore')"
      :hint="t('moments.list.showMoreHint')"
      :disabled="disabled"
      @update:model-value="emit('showMore', $event)"
    />
  </div>
</template>

<style scoped>
.moment-list {
  display: grid;
  gap: var(--space-3);
}

.moment-list__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.moment-list__possible {
  display: grid;
  gap: var(--space-3);
}

.moment-list__cards {
  display: grid;
  gap: var(--space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}
</style>
