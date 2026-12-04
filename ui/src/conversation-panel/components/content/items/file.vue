<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ChatFile } from '@/api/types'
import MkAudio from '@/components/global/mk-media-preview/MkAudio.vue'
import MkVideo from '@/components/global/mk-media-preview/MkVideo.vue'
import FileUploadCard from '@/components/mk-drag-upload/FileUploadCard.vue'
import { getFilePreviewType } from '../../../right-sidebar/file-preview/index'
import { downloadChatFile } from '../../../right-sidebar/file-preview/loader'
import { useRightSidebarStoreOptional } from '../../../right-sidebar/index'
import { useFileRequestHeaders } from '../../../view/index'
import { getFileExtension, isAudio, isImage, isVideo } from '@/utils/icon'
import { formatFileSize } from '@/utils/number'

defineOptions({ name: 'ContentFileItem' })

const props = defineProps<{
  content: { file_list?: ChatFile[] | null }
}>()

const { t } = useI18n({ useScope: 'global' })
// 对话视图内可在右侧预览，工作流执行详情等无右侧栏时直接下载
const rightSidebar = useRightSidebarStoreOptional()
const getFileRequestHeaders = useFileRequestHeaders()

type FileKind = 'image' | 'audio' | 'video' | 'file'

function getFileKind(fileName: string): FileKind {
  if (isImage(fileName)) return 'image'
  if (isAudio(fileName)) return 'audio'
  if (isVideo(fileName)) return 'video'
  return 'file'
}

// 按扩展名决定渲染方式：图片直接展示，音视频可播放，其余文件可下载
const chatFiles = computed(() =>
  (props.content.file_list ?? []).map((file, index) => ({
    ...file,
    status: 'success' as const,
    key: file.file_id ?? file.url ?? String(index),
    kind: getFileKind(file.name),
    src: file.url ?? '',
  })),
)
const imageFiles = computed(() => chatFiles.value.filter((file) => file.kind === 'image' && file.src))
const otherFiles = computed(() => chatFiles.value.filter((file) => file.kind !== 'image'))
const imageSources = computed(() => imageFiles.value.map((file) => file.src))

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
  <div class="mk-conversation-file-content max-w-full space-y-2">
    <div v-if="otherFiles.length" class="flex max-w-full flex-wrap gap-2">
      <div v-for="file in otherFiles" :key="file.key" class="w-60 max-w-full">
        <!-- 播放音频 -->
        <MkAudio v-if="file.kind === 'audio'" :src="file.src" :name="file.name">
          <FileUploadCard :file="file" :description="getFileDescription(file)" :show-remove="false" class="cursor-pointer rounded-lg!" />
        </MkAudio>
        <!-- 播放视频 -->
        <MkVideo v-else-if="file.kind === 'video'" :src="file.src" :name="file.name">
          <FileUploadCard :file="file" :description="getFileDescription(file)" :show-remove="false" class="cursor-pointer rounded-lg!" />
        </MkVideo>
        <!-- 预览或下载文件 -->
        <FileUploadCard
          v-else
          :file="file"
          :description="getFileDescription(file)"
          :show-remove="false"
          class="cursor-pointer rounded-lg!"
          @click="openFile(file)"
        />
      </div>
    </div>
    <div v-if="imageFiles.length" class="flex max-w-full flex-wrap gap-2">
      <!-- 查看大图 -->
      <el-image
        v-for="(file, index) in imageFiles"
        :key="file.key"
        :src="file.src"
        :alt="file.name"
        :preview-src-list="imageSources"
        :initial-index="index"
        fit="contain"
        preview-teleported
        class="max-h-80 max-w-full cursor-pointer rounded-lg"
      />
    </div>
  </div>
</template>
