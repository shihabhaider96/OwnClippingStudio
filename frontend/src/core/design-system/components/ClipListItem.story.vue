<script setup lang="ts">
import ThemePair from '../story/ThemePair.vue'
import ClipListItem from './ClipListItem.vue'
import TextButton from './TextButton.vue'
</script>

<template>
  <Story title="Design system/ClipListItem">
    <Variant title="Queued"
      ><ThemePair
        ><ClipListItem
          title="Clip 1"
          range-label="0:00:00 – 0:00:30"
          status="queued"
          status-label="Waiting" /></ThemePair
    ></Variant>
    <Variant title="Processing"
      ><ThemePair
        ><ClipListItem
          title="Clip 2"
          range-label="0:00:30 – 0:01:00"
          status="processing"
          status-label="Cutting video…" /></ThemePair
    ></Variant>
    <Variant title="Done with actions">
      <ThemePair>
        <ClipListItem
          title="Clip 3"
          range-label="0:01:00 – 0:01:30"
          status="done"
          status-label="Ready"
          :duration-seconds="30"
        >
          <template #actions
            ><TextButton>Play</TextButton><TextButton>Download</TextButton
            ><TextButton danger>Delete</TextButton></template
          >
        </ClipListItem>
      </ThemePair>
    </Variant>
    <Variant title="Failed"
      ><ThemePair
        ><ClipListItem
          title="Clip 4"
          range-label="0:01:30 – 0:02:00"
          status="failed"
          status-label="Failed"
          ><template #actions><TextButton>Retry</TextButton></template></ClipListItem
        ></ThemePair
      ></Variant
    >
  </Story>
</template>
