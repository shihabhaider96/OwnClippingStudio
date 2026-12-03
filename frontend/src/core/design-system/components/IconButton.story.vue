<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import IconButton from './IconButton.vue'
</script>

<template>
  <Story title="Design system/IconButton">
    <Variant title="Default">
      <ThemePair>
        <IconButton label="Delete">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13" />
          </svg>
        </IconButton>
      </ThemePair>
    </Variant>
    <Variant title="Disabled">
      <ThemePair>
        <IconButton label="Delete" disabled>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13" />
          </svg>
        </IconButton>
      </ThemePair>
    </Variant>
  </Story>
</template>
