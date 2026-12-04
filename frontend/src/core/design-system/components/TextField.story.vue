<script setup lang="ts">
import { ref } from 'vue'
import ThemePair from '../story/ThemePair.vue'
import TextField from './TextField.vue'

const empty = ref('')
const filled = ref('https://example.com/watch?v=abc')
const invalid = ref('not a link')
const urdu = ref('آخر تک دیکھیں!')
</script>

<template>
  <Story title="Design system/TextField">
    <Variant title="Default"
      ><ThemePair
        ><TextField
          v-model="empty"
          label="Video link"
          placeholder="Paste a link"
          hint="YouTube and many other sites work." /></ThemePair
    ></Variant>
    <Variant title="Filled"
      ><ThemePair><TextField v-model="filled" label="Video link" /></ThemePair
    ></Variant>
    <Variant title="Limited length"
      ><ThemePair
        ><TextField
          v-model="filled"
          label="Hook text"
          :maxlength="40"
          hint="Characters: 31 / 40. Long text shrinks to fit." /></ThemePair
    ></Variant>
    <Variant title="Urdu (typed right to left)"
      ><ThemePair><TextField v-model="urdu" label="Hook text" /></ThemePair
    ></Variant>
    <Variant title="Disabled"
      ><ThemePair><TextField v-model="filled" label="Video link" disabled /></ThemePair
    ></Variant>
    <Variant title="Error"
      ><ThemePair
        ><TextField
          v-model="invalid"
          label="Video link"
          error="That does not look like a link. Paste the full address starting with https://." /></ThemePair
    ></Variant>
  </Story>
</template>
