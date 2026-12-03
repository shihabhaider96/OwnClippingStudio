<script setup lang="ts">
import { ref } from 'vue'
import ThemePair from '../story/ThemePair.vue'
import SwitchField from './SwitchField.vue'

const off = ref(false)
const on = ref(true)
</script>

<template>
  <Story title="Design system/SwitchField">
    <Variant title="Off"
      ><ThemePair
        ><SwitchField
          v-model="off"
          label="Keep downloaded videos"
          hint="Saves the full video so more clips need no new download." /></ThemePair
    ></Variant>
    <Variant title="On"
      ><ThemePair
        ><SwitchField
          v-model="on"
          label="Keep downloaded videos"
          hint="Saves the full video so more clips need no new download." /></ThemePair
    ></Variant>
    <Variant title="Without hint"
      ><ThemePair><SwitchField v-model="on" label="Keep downloaded videos" /></ThemePair
    ></Variant>
    <Variant title="Disabled"
      ><ThemePair
        ><SwitchField
          v-model="on"
          label="Keep downloaded videos"
          hint="Saving…"
          disabled /></ThemePair
    ></Variant>
  </Story>
</template>
