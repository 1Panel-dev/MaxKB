<script setup lang="ts">
import { camelCase } from 'lodash'
import { useI18n } from 'vue-i18n'
import type { ExecutionNodeDetail } from '@/workflow-canvas/execution-details/types'
import BaseHeader from '@/workflow-canvas/execution-details/BaseHeader.vue'
import DetailContainer from '@/workflow-canvas/execution-details/DetailContainer.vue'

defineOptions({ name: 'KnowledgeToolNodeDetail' })
const { t } = useI18n({ useScope: 'global' })

defineProps<{
  data: ExecutionNodeDetail
}>()
</script>

<template>
  <DetailContainer :data="data">
    <template #header>
      <BaseHeader :data="data" />
    </template>

    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('workflow.knowledgeTool.function.label') }}</h6>
      <div>{{ data.function_name ? t(`workflow.knowledgeTool.function.${camelCase(data.function_name)}`) : '-' }}</div>
    </div>

    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('execution.details.inputParams') }}</h6>
      <div class="break-all space-y-2">
        <p v-for="(value, name) in data.params" :key="name">
          <span class="text-N600">{{ name }}：</span>
          {{ value }}
        </p>
      </div>
    </div>

    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('execution.details.outputParams') }}</h6>
      <div class="break-all whitespace-pre-wrap">{{ data.result || '-' }}</div>
    </div>
  </DetailContainer>
</template>
