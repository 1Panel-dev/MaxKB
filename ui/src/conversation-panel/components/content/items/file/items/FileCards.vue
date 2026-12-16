<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { ChatFile } from '@/api/types'
import type { ReplyFile } from '../types'
import FileUploadCard from '@/components/mk-drag-upload/FileUploadCard.vue'
import { getFilePreviewType } from '../../../../../right-sidebar/file-preview/index'
import { downloadChatFile } from '../../../../../right-sidebar/file-preview/loader'
import { useRightSidebarStoreOptional } from '../../../../../right-sidebar/index'
import { useFileRequestHeaders } from '../../../../../view/index'
import { getFileExtension } from '@/utils/icon'
import { formatFileSize } from '@/utils/number'

defineOptions({ name: 'ContentFileCards' })

defineProps<{ files: ReplyFile[] }>()

const { t } = useI18n({ useScope: 'global' })
// 对话视图内可在右侧预览，工作流执行详情等无右侧栏时直接下载
const rightSidebar = useRightSidebarStoreOptional()
const getFileRequestHeaders = useFileRequestHeaders()

// PDF、HTML、文本类文件在右侧预览，其余文件下载
function openFile(file: ChatFile) {
  if (!file.url) return
  if (rightSidebar && getFilePreviewType(file.name)) rightSidebar.showFilePreview({ name: file.name, url: file.url })
  else void downloadChatFile(file.url, file.name, getFileRequestHeaders())
}

function getFileDescription(file: ChatFile) {
  const extension = getFileExtension(file.name) || t('common.labels.file')
  return file.size == null ? extension : `${extension} – ${formatFileSize(file.size)}`
}
</script>

<template>
  <div class="flex max-w-full flex-wrap gap-2">
    <!-- 预览或下载文件 -->
    <FileUploadCard
      v-for="file in files"
      :key="file.key"
      :file="file"
      :description="getFileDescription(file)"
      :show-remove="false"
      class="w-60 max-w-full cursor-pointer rounded-lg!"
      @click="openFile(file)"
    />
  </div>
</template>
