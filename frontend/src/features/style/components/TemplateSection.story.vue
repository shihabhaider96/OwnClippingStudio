<script setup lang="ts">
import ThemePair from '@/core/design-system/story/ThemePair.vue'
import TemplateSection from './TemplateSection.vue'

const options = [
  { value: 'none', title: 'None', description: 'No intro. The clip starts right away.' },
  { value: 'hook_text', title: 'Hook text', description: 'Big bold text pops in.' },
  { value: 'fade_in', title: 'Fade in', description: 'The clip starts from black.' },
]

const text = {
  label: 'Hook text',
  value: 'Nobody expected this',
  placeholder: 'Wait for it…',
  hint: 'Characters: 20 / 40. Long text shrinks to fit.',
  maxLength: 40,
}
</script>

<template>
  <Story title="Features/Style/TemplateSection">
    <Variant title="Default"
      ><ThemePair
        ><TemplateSection
          title="Intro"
          description="The first seconds of every clip."
          :options="options"
          selected="none" /></ThemePair
    ></Variant>
    <Variant title="Template with text"
      ><ThemePair
        ><TemplateSection
          title="Intro"
          description="The first seconds of every clip."
          :options="options"
          selected="hook_text"
          :text="text" /></ThemePair
    ></Variant>
    <Variant title="Disabled"
      ><ThemePair
        ><TemplateSection
          title="Intro"
          description="The first seconds of every clip."
          :options="options"
          selected="hook_text"
          :text="text"
          disabled /></ThemePair
    ></Variant>
  </Story>
</template>
