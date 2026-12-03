<script setup lang="ts" generic="T extends string">
import OptionCard from '@/core/design-system/components/OptionCard.vue'
import SectionHeader from '@/core/design-system/components/SectionHeader.vue'
import TextField from '@/core/design-system/components/TextField.vue'

/** One template card. */
export interface TemplateOption<V> {
  value: V
  title: string
  description: string
}

/** The text field of the chosen template. */
export interface TemplateText {
  label: string
  value: string
  placeholder: string
  hint: string
  maxLength: number
}

defineProps<{
  /** Heading, e.g. "Intro". */
  title: string
  /** One helper line under the heading. */
  description: string
  /** The templates, in order. */
  options: TemplateOption<T>[]
  /** The chosen template. */
  selected: T
  /** Shown only while the chosen template has text. */
  text?: TemplateText | null
  /** Disables the cards and the field. */
  disabled?: boolean
}>()

defineEmits<{
  /** A template card was chosen. */
  (e: 'select', value: T): void
  /** The template's text was typed. */
  (e: 'text', value: string): void
}>()
</script>

<template>
  <div class="template-section">
    <SectionHeader :title="title" :description="description" />
    <div class="template-section__cards" role="group" :aria-label="title">
      <OptionCard
        v-for="option in options"
        :key="option.value"
        :title="option.title"
        :description="option.description"
        :selected="option.value === selected"
        :disabled="disabled"
        @select="$emit('select', option.value)"
      />
    </div>
    <TextField
      v-if="text"
      :model-value="text.value"
      :label="text.label"
      :placeholder="text.placeholder"
      :hint="text.hint"
      :maxlength="text.maxLength"
      :disabled="disabled"
      @update:model-value="$emit('text', $event)"
    />
  </div>
</template>

<style scoped>
.template-section {
  display: grid;
  gap: var(--space-4);
}

.template-section__cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(var(--size-template-card), 1fr));
  gap: var(--space-3);
}
</style>
