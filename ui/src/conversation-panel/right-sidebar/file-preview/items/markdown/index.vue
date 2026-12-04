<script setup lang="ts">
import type { PreviewFile } from '../../index'
import { fetchPreviewFile, usePreviewLoader } from '../../loader'
import FilePreviewStatus from '../../status.vue'

defineOptions({ name: 'FilePreviewMarkdown' })

const props = defineProps<{ file: PreviewFile }>()

const { data: text, loading, error } = usePreviewLoader(async (signal) => (await fetchPreviewFile(props.file.url, signal)).text())
</script>

<template>
  <!-- Markdown 渲染为富文本 -->
  <div class="relative h-full">
    <div v-if="text !== undefined" class="h-full overflow-auto">
      <MdPreview class="p-6" :model-value="text" no-img-zoom-in />
    </div>
    <FilePreviewStatus :loading="loading" :error="error" />
  </div>
</template>
