<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { ChatFile } from '@/api/types'
import type { ReplyFile } from '../types'
import FileUploadCard from '@/components/mk-drag-upload/FileUploadCard.vue'
import { useOpenChatFile } from '../open-file'
import { getFileExtension } from '@/utils/icon'
import { formatFileSize } from '@/utils/number'

defineOptions({ name: 'ContentFileCards' })

defineProps<{ files: ReplyFile[] }>()

const { t } = useI18n({ useScope: 'global' })
const openFile = useOpenChatFile()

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
