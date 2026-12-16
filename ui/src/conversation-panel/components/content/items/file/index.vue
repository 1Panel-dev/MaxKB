<script setup lang="ts">
import { computed, reactive } from 'vue'
import type { ChatFile } from '@/api/types'
import type { ReplyFile, ReplyFileGroup, ReplyFileKind } from './types'
import AudioPlayer from './items/AudioPlayer.vue'
import FileCards from './items/FileCards.vue'
import ImageGroup from './items/ImageGroup.vue'
import VideoPlayer from './items/VideoPlayer.vue'
import { isAudio, isImage, isVideo } from '@/utils/icon'

defineOptions({ name: 'ContentFileItem' })

const props = defineProps<{
  content: { file_list?: ChatFile[] | null }
}>()

// 播放失败的音视频退回文件卡片，避免历史消息批量弹出错误提示
const failedMediaKeys = reactive(new Set<string>())

function getFileKind(fileName: string): ReplyFileKind {
  if (isImage(fileName)) return 'image'
  if (isAudio(fileName)) return 'audio'
  if (isVideo(fileName)) return 'video'
  return 'file'
}

const replyFiles = computed<ReplyFile[]>(() =>
  (props.content.file_list ?? []).map((file, index) => {
    const key = file.file_id ?? file.url ?? String(index)
    const src = file.url ?? ''
    const kind = getFileKind(file.name)
    const playable = kind === 'audio' || kind === 'video'
    return {
      ...file,
      status: 'success' as const,
      key,
      src,
      kind: playable && (!src || failedMediaKeys.has(key)) ? 'file' : kind,
    }
  }),
)

// 按 file_list 原顺序分组渲染
const replyFileGroups = computed(() =>
  replyFiles.value.reduce<ReplyFileGroup[]>((groups, file) => {
    const lastGroup = groups.at(-1)
    if (file.kind === 'audio' || file.kind === 'video') groups.push({ key: file.key, kind: file.kind, file })
    else if (lastGroup && 'files' in lastGroup && lastGroup.kind === file.kind) lastGroup.files.push(file)
    else groups.push({ key: file.key, kind: file.kind, files: [file] })
    return groups
  }, []),
)
// 整条回复的图片共用一个预览列表，可跨分组切换
const imageSources = computed(() => replyFiles.value.filter((file) => file.kind === 'image').map((file) => file.src))
</script>

<template>
  <div class="mk-conversation-file-content max-w-full space-y-2">
    <template v-for="group in replyFileGroups" :key="group.key">
      <ImageGroup v-if="'files' in group && group.kind === 'image'" :files="group.files" :image-sources="imageSources" />
      <VideoPlayer v-else-if="group.kind === 'video'" :file="group.file" @error="failedMediaKeys.add(group.file.key)" />
      <AudioPlayer v-else-if="group.kind === 'audio'" :file="group.file" @error="failedMediaKeys.add(group.file.key)" />
      <FileCards v-else-if="'files' in group" :files="group.files" />
    </template>
  </div>
</template>
