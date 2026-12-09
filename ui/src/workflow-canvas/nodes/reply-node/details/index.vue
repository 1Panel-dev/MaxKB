<script setup lang="ts">
import { computed } from 'vue'
import DOMPurify from 'dompurify'
import { useI18n } from 'vue-i18n'
import type { ChatFile } from '@/api/types'
import type { ExecutionNodeDetail } from '@/workflow-canvas/execution-details/types'
import EchartsItem from '@/conversation-panel/components/content/items/echarts.vue'
import FileItem from '@/conversation-panel/components/content/items/file.vue'
import MarkdownRenderer from '@/conversation-panel/components/markdown-renderer/index.vue'
import BaseHeader from '@/workflow-canvas/execution-details/BaseHeader.vue'
import DetailContainer from '@/workflow-canvas/execution-details/DetailContainer.vue'
import { REPLY_CONTENT_TYPE_LABELS } from '../constant'

defineOptions({ name: 'ReplyNodeDetail' })
const { t } = useI18n({ useScope: 'global' })

const props = defineProps<{
  data: ExecutionNodeDetail
}>()

const contentType = computed(() => props.data.content_type || 'TEXT')
const sanitizedHtml = computed(() => (contentType.value === 'HTML' ? DOMPurify.sanitize(String(props.data.answer ?? '')) : ''))
const fileList = computed(() => (contentType.value === 'FILE' && Array.isArray(props.data.answer) ? (props.data.answer as ChatFile[]) : []))
const toolAnswer = computed(() => (contentType.value === 'TOOL' ? JSON.stringify(props.data.answer ?? [], null, 2) : ''))
</script>

<template>
  <DetailContainer :data="data">
    <template #header>
      <BaseHeader :data="data" />
    </template>

    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('workflow.reply.format.label') }}</h6>
      <div>
        {{ REPLY_CONTENT_TYPE_LABELS[contentType] ?? contentType }}
      </div>
    </div>
    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('workflow.reply.content.label') }}</h6>
      <div>
        <el-scrollbar max-height="150">
          <template v-if="!data.answer || ((contentType === 'TOOL' || contentType === 'FILE') && !data.answer.length)">-</template>
          <!-- eslint-disable-next-line vue/no-v-html -- 内容已经 DOMPurify 净化 -->
          <div v-else-if="contentType === 'HTML'" v-html="sanitizedHtml" />
          <EchartsItem v-else-if="contentType === 'ECHARTS'" :content="{ content: String(data.answer) }" />
          <FileItem v-else-if="contentType === 'FILE'" :content="{ file_list: fileList }" />
          <div v-else-if="contentType === 'TOOL'" class="whitespace-pre-wrap break-all">{{ toolAnswer }}</div>
          <MarkdownRenderer v-else :source="String(data.answer)" />
        </el-scrollbar>
      </div>
    </div>
  </DetailContainer>
</template>
