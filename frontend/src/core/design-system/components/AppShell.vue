<script setup lang="ts">
/** Page frame: top bar, scrollable content and a bottom action bar (one primary button). */
</script>

<template>
  <div class="app-shell">
    <header class="app-shell__top">
      <slot name="top" />
    </header>
    <main class="app-shell__content">
      <slot />
    </main>
    <footer class="app-shell__actions">
      <slot name="actions" />
    </footer>
  </div>
</template>

<style scoped>
.app-shell {
  display: grid;
  grid-template-rows: auto 1fr auto;
  min-height: 100vh;
}

.app-shell__top,
.app-shell__actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-3) var(--space-5);
  background: var(--color-surface);
}

.app-shell__top {
  border-bottom: var(--border-width) solid var(--color-border);
}

.app-shell__actions {
  justify-content: flex-end;
  border-top: var(--border-width) solid var(--color-border);
}

.app-shell__content {
  width: 100%;
  max-width: var(--size-content-max);
  margin: 0 auto;
  padding: var(--space-6) var(--space-5);
}
</style>
