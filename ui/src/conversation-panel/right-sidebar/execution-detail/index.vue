<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import ExecutionDetailContent from '@/workflow-canvas/execution-details/index.vue'
import { WorkflowMode } from '@/workflow-canvas/types'
import { useRightSidebarStore } from '../index'
import { useViewType } from '@/conversation-panel/view';

withDefaults(defineProps<{ workflowMode?: WorkflowMode }>(), {
  workflowMode: WorkflowMode.Application,
})
const viewType = useViewType()
const { t } = useI18n({ useScope: 'global' })
const { executionDetail, closeRightSide } = useRightSidebarStore()
const { executionDetails: detail, loading } = executionDetail
</script>

<template>
  <!-- 右侧内容区:执行详情。消息区点击「执行详情」时按记录拉取后写入 -->
  <div class="execution-detail-panel flex-column h-full">
    <div class="flex-between shrink-0 px-6 py-4 border-b">

      <div class="flex">
        <el-button v-if="viewType === 'EMBED'" text @click="closeRightSide()">
          <MkIcon name="icon_arrow-left_outlined" size="18" />
        </el-button>
        <h4>{{ t('execution.details.title') }}</h4>
      </div>
      <!-- 关闭执行详情 -->
      <el-button v-if="viewType !== 'EMBED'" text @click="closeRightSide()">
        <MkIcon name="icon_close_outlined" size="18" />
      </el-button>
    </div>
    <el-scrollbar v-loading="loading" class="min-h-0 flex-1" view-class="p-6">
      <ExecutionDetailContent v-if="detail && detail.length" :detail="detail" :workflow-mode="workflowMode" />
      <el-empty v-else-if="!loading" :description="t('execution.details.empty')" :image-size="80" />
    </el-scrollbar>
  </div>
</template>
<style scoped lang="scss"></style>
