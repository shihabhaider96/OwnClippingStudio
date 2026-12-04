<template>
  <!-- `role="status"`: screen readers hear the new summary after a choice changes it. -->
  <p class="summary-note" role="status"><slot /></p>
</template>

<style scoped>
.summary-note {
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  background: var(--color-primary-soft);
  font-weight: var(--font-weight-semibold);
}
</style>
