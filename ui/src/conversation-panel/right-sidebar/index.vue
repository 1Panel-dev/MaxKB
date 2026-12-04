<script setup lang="ts">
import ExecutionDetail from './execution-detail/index.vue'
import FilePreview from './file-preview/index.vue'
import { RIGHT_SIDEBAR_PANEL, useRightSidebarStore } from './index'
import KnowledgeSource from './knowledge-source/index.vue'

defineOptions({ name: 'RightSidebar' })

const { panel } = useRightSidebarStore()
</script>

<template>
  <!-- 右侧栏：按当前面板展示执行详情、知识来源或文件预览 -->
  <KnowledgeSource v-if="panel === RIGHT_SIDEBAR_PANEL.KNOWLEDGE_SOURCE" />
  <FilePreview v-else-if="panel === RIGHT_SIDEBAR_PANEL.FILE_PREVIEW" />
  <ExecutionDetail v-else />
</template>
