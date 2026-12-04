<script setup lang="ts">
import { useId } from 'vue'
import TextButton from '@/core/design-system/components/TextButton.vue'

/** One job of the history, already put into words. */
export interface HistoryItem {
  id: string
  title: string
  /** When it was made and how many clips it has. */
  detail: string
  /** Accessible name of the open button, which names the job. */
  openLabel: string
}

defineProps<{
  /** Jobs, newest first. */
  items: HistoryItem[]
  /** The job shown on the screen. */
  currentId: string | null
  /** Text of the open button. */
  openText: string
  /** Text that marks the shown job. */
  shownText: string
}>()

defineEmits<{
  /** Show the clips of this job. */
  (e: 'open', id: string): void
}>()

const listId = useId()
</script>

<template>
  <ul :id="listId" class="job-history">
    <li v-for="item in items" :key="item.id" class="job-history__row">
      <div class="job-history__text">
        <p class="job-history__title" dir="auto">{{ item.title }}</p>
        <p class="job-history__detail">{{ item.detail }}</p>
      </div>
      <p v-if="item.id === currentId" class="job-history__shown" aria-current="true">
        {{ shownText }}
      </p>
      <TextButton v-else :aria-label="item.openLabel" @click="$emit('open', item.id)">
        {{ openText }}
      </TextButton>
    </li>
  </ul>
</template>

<style scoped>
.job-history {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.job-history__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-2) 0;
  border-bottom: var(--border-width) solid var(--color-border);
}

.job-history__row:last-child {
  border-bottom: 0;
}

.job-history__text {
  min-width: 0;
}

.job-history__title {
  overflow-wrap: anywhere;
  font-weight: var(--font-weight-semibold);
}

.job-history__detail {
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.job-history__shown {
  flex: none;
  padding: 0 var(--space-3);
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}
</style>
