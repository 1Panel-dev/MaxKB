<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ChatContent } from '@/api/types'

const props = defineProps<{ progressContent: ChatContent | null }>()
const { t } = useI18n({ useScope: 'global' })
const nodeName = computed(() => props.progressContent?.node_info?.name)
</script>

<template>
  <div v-if="nodeName" class="mk-gray-card-sm flex w-fit max-w-full items-center gap-2 text-base text-N900">
    <LoadingIcon :size="16" class="shrink-0" />
    <span class="truncate">{{ t('chat.message.executingNode', { name: nodeName }) }}</span>
  </div>
</template>
