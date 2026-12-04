<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { ExecutionNodeDetail } from '@/workflow-canvas/execution-details/types'
import BaseHeader from '@/workflow-canvas/execution-details/BaseHeader.vue'
import DetailContainer from '@/workflow-canvas/execution-details/DetailContainer.vue'

defineOptions({ name: 'VariableAssignNodeDetail' })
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

    <!-- 输入参数 -->
    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('execution.details.inputParams') }}</h6>
      <el-scrollbar max-height="500" class="-mr-3" view-class="pr-3">
        <div class="space-y-2">
          <p v-for="(assignment, assignmentIndex) in data.result_list" :key="assignmentIndex">
            <span class="text-N600">{{ assignment.name }} ({{ assignment.input_type }})：</span>
            {{ assignment.input_value }}
          </p>
        </div>
      </el-scrollbar>
    </div>

    <!-- 输出参数 -->
    <div class="mk-gray-card-sm">
      <h6 class="mb-2">{{ t('execution.details.outputParams') }}</h6>
      <el-scrollbar max-height="500" class="-mr-3" view-class="pr-3">
        <div class="space-y-2">
          <p v-for="(assignment, assignmentIndex) in data.result_list" :key="assignmentIndex">
            <span class="text-N600">{{ assignment.name }} ({{ assignment.output_type }})：</span>
            {{ assignment.output_value }}
          </p>
        </div>
      </el-scrollbar>
    </div>
  </DetailContainer>
</template>
