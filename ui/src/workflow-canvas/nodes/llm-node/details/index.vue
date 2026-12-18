<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { ExecutionNodeDetail } from '@/workflow-canvas/execution-details/types'
import MarkdownRenderer from '@/conversation-panel/components/markdown-renderer/index.vue'
import BaseHeader from '@/workflow-canvas/execution-details/BaseHeader.vue'
import DetailContainer from '@/workflow-canvas/execution-details/DetailContainer.vue'

defineOptions({ name: 'LlmNodeDetail' })
const { t } = useI18n({ useScope: 'global' })

defineProps<{
  data: ExecutionNodeDetail
}>()

function formatJson(value: unknown) {
  return JSON.stringify(value, null, 2)
}
</script>

<template>
  <DetailContainer :data="data">
    <template #header>
      <BaseHeader :data="data" show-tokens />
    </template>
    <!-- 系统提示词 -->
    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('workflow.systemPrompt.label') }}</h6>
      <el-scrollbar max-height="500" class="-mr-3" view-class="pr-3">
        {{ data.system || '-' }}
      </el-scrollbar>
    </div>
    <!-- 用户提示词 -->
    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('workflow.userPrompt.label') }}</h6>
      <el-scrollbar max-height="500" class="-mr-3" view-class="pr-3">
        {{ data.prompt || '-' }}
      </el-scrollbar>
    </div>

    <!-- 上下文 -->
    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('workflow.llm.context.label') }}</h6>
      <el-scrollbar max-height="500" class="-mr-3" view-class="pr-3">
        <div class="space-y-2">
          <p v-if="data.message_list_omitted > 0" class="text-N600">
            {{ t('execution.details.omittedMessages', { count: data.message_list_omitted }) }}
          </p>
          <template v-if="data.message_list?.length > 0">
            <p v-for="(message, messageIndex) in data.message_list" :key="messageIndex" class="whitespace-pre-wrap">
              <span class="text-N600">{{ message.role }}：</span>
              <span>{{ message.content }}</span>
            </p>
          </template>
          <template v-else>-</template>
        </div>
      </el-scrollbar>
    </div>
    <!-- 结束原因 -->
    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('workflow.llm.finishReason') }}</h6>
      <div>{{ data.finish_reason || '-' }}</div>
    </div>
    <!-- 回答内容 -->
    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('workflow.answer.label') }}</h6>
      <el-scrollbar max-height="500" class="-mr-3" view-class="pr-3">
        <MarkdownRenderer v-if="data.content" :source="data.content" />
        <template v-else>-</template>
      </el-scrollbar>
    </div>

    <!-- 拒答内容 -->
    <div v-if="data.is_refusal" class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('workflow.llm.refusal') }}</h6>
      <div class="whitespace-pre-wrap">{{ data.refusal || '-' }}</div>
    </div>

    <!-- 工具调用 -->
    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('workflow.llm.toolCalls') }}</h6>
      <div class="whitespace-pre-wrap break-all">
        {{ data.tool_calls?.length > 0 ? formatJson(data.tool_calls) : '-' }}
      </div>
    </div>
  </DetailContainer>
</template>
