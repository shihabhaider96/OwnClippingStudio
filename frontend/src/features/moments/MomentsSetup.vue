<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import ConfirmDialog from '@/core/design-system/components/ConfirmDialog.vue'
import { formatBytes } from '@/core/utils/bytes'
import MomentList from './components/MomentList.vue'
import MomentSearchPanel from './components/MomentSearchPanel.vue'
import { useMomentsStore } from './momentsStore'

defineProps<{
  /** Length of the whole video in seconds. */
  videoSeconds: number
}>()

const { t } = useI18n()
const store = useMomentsStore()

/** What the download question lists: every file with its size, and the sum. */
const downloadMessage = computed(() => {
  const items = store.data?.downloads ?? []
  const list = items
    .map((item) =>
      t('moments.consent.item', {
        name: t(`moments.consent.names.${item.name}`),
        size: formatBytes(item.sizeBytes),
      }),
    )
    .join(t('moments.consent.separator'))
  const total = formatBytes(items.reduce((sum, item) => sum + item.sizeBytes, 0))
  return t('moments.consent.message', { list, total })
})
</script>

<template>
  <div class="moments-setup">
    <MomentSearchPanel
      :data="store.data"
      :language="store.language"
      :quality="store.quality"
      :error="store.error"
      :starting="store.starting"
      @choose="store.choose($event)"
      @find="store.find()"
      @again="store.searchAgain()"
      @cancel="store.cancel()"
    />
    <MomentList
      v-if="store.moments.length > 0"
      :moments="store.shown"
      :show-more="store.data?.showMore"
      :categories="store.categories"
      :filter="store.filter"
      :total="store.strongCount"
      :selected="store.picked.length"
      :video-seconds="videoSeconds"
      :sentences="store.sentences"
      @show-more="store.showMore($event)"
      @filter="store.showCategory($event)"
      @select-all="store.selectShown($event)"
      @toggle="(id, selected) => store.toggle(id, selected)"
      @play="store.play($event)"
      @need-sentences="store.loadSentences()"
      @apply="(id, first, last) => store.change(id, { first, last })"
    />
    <ConfirmDialog
      v-if="store.asking"
      :open="store.asking"
      :title="t('moments.consent.title')"
      :message="downloadMessage"
      :confirm-label="t('moments.consent.confirm')"
      :cancel-label="t('moments.consent.cancel')"
      @confirm="store.confirmDownload()"
      @cancel="store.declineDownload()"
    />
  </div>
</template>

<style scoped>
.moments-setup {
  display: grid;
  gap: var(--space-5);
}
</style>
