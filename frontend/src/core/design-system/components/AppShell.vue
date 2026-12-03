<script setup lang="ts">
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
</script>

<template>
  <div class="app-shell">
    <a class="app-shell__skip" href="#main-content">{{ t('app.skipToContent') }}</a>
    <header class="app-shell__top">
      <div class="app-shell__brand"><slot name="brand" /></div>
      <div class="app-shell__steps"><slot name="steps" /></div>
      <div class="app-shell__tools"><slot name="tools" /></div>
    </header>
    <main
      id="main-content"
      class="app-shell__content"
      :class="{ 'app-shell__content--split': $slots.preview }"
    >
      <div class="app-shell__settings"><slot name="settings" /></div>
      <aside v-if="$slots.preview" class="app-shell__preview"><slot name="preview" /></aside>
    </main>
    <footer class="app-shell__actions"><slot name="actions" /></footer>
  </div>
</template>

<style scoped>
.app-shell {
  display: grid;
  grid-template-rows: auto 1fr auto;
  min-height: 100vh;
}

.app-shell__skip:not(:focus) {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
}

.app-shell__skip {
  padding: var(--space-2) var(--space-4);
  background: var(--color-surface);
  color: var(--color-text);
}

.app-shell__top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3) var(--space-5);
  padding: var(--space-3) var(--space-5);
  border-bottom: var(--border-width) solid var(--color-border);
  background: var(--color-surface);
}

.app-shell__brand {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
}

.app-shell__steps {
  display: flex;
  flex: 1;
  justify-content: center;
}

.app-shell__tools {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.app-shell__content {
  display: grid;
  gap: var(--space-5);
  width: 100%;
  max-width: var(--size-content-max);
  margin: 0 auto;
  padding: var(--space-6) var(--space-5);
  align-content: start;
}

.app-shell__settings,
.app-shell__preview {
  display: grid;
  gap: var(--space-5);
  align-content: start;
  min-width: 0;
}

.app-shell__actions {
  position: sticky;
  bottom: 0;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-5);
  border-top: var(--border-width) solid var(--color-border);
  background: var(--color-surface);
  box-shadow: var(--shadow-up);
}

/* Media queries cannot read CSS variables, so the breakpoint is written out here:
   settings (left) and preview (right) sit side by side from 60rem; below that they stack. */
@media (min-width: 60rem) {
  .app-shell__content--split {
    grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
  }

  .app-shell__preview {
    /* A stretched grid item has no room to stick; only as tall as its content it stays in view. */
    align-self: start;
    position: sticky;
    top: var(--space-5);
  }
}

@media (max-width: 40rem) {
  .app-shell__steps {
    flex-basis: 100%;
    order: 3;
  }

  .app-shell__tools {
    margin-inline-start: auto;
  }

  .app-shell__content,
  .app-shell__top,
  .app-shell__actions {
    padding-inline: var(--space-4);
  }
}
</style>
