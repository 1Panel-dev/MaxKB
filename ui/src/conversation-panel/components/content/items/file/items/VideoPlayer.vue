<script setup lang="ts">
import { computed } from 'vue'
import type { ReplyFile } from '../types'

defineOptions({ name: 'ContentFileVideoPlayer' })

const props = defineProps<{ file: ReplyFile }>()
const emit = defineEmits<{ error: [] }>()

// 预加载元数据并定位到首帧附近，作为视频封面（Safari 需要时间片段才显示首帧）
const videoSource = computed(() => (props.file.src.includes('#') ? props.file.src : `${props.file.src}#t=0.1`))
</script>

<template>
  <!-- 播放视频 -->
  <video
    :src="videoSource"
    :title="file.name"
    controls
    preload="metadata"
    playsinline
    class="block max-h-80 max-w-full rounded-lg bg-black"
    @error="emit('error')"
  />
</template>
