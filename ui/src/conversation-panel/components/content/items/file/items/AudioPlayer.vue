<script setup lang="ts">
import type { ReplyFile } from '../types'

defineOptions({ name: 'ContentFileAudioPlayer' })

defineProps<{ file: ReplyFile }>()
const emit = defineEmits<{ error: [] }>()
</script>

<template>
  <div class="w-80 max-w-full">
    <p class="mb-1 truncate text-sm text-N500" :title="file.name">{{ file.name }}</p>
    <!-- 播放音频 -->
    <audio :src="file.src" controls preload="metadata" class="block w-full" @error="emit('error')" />
  </div>
</template>
