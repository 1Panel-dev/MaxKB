<script setup lang="ts">
import type { ReplyFile } from '../types'

defineOptions({ name: 'ContentFileImageGroup' })

defineProps<{ files: ReplyFile[]; imageSources: string[] }>()
</script>

<template>
  <div class="flex max-w-full flex-wrap gap-2">
    <!-- 查看大图 -->
    <el-image
      v-for="file in files"
      :key="file.key"
      :src="file.src"
      :alt="file.name"
      :preview-src-list="imageSources"
      :initial-index="imageSources.indexOf(file.src)"
      fit="contain"
      preview-teleported
      class="max-h-80 max-w-full cursor-pointer rounded-lg"
    />
  </div>
</template>
