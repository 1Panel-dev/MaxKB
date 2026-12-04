<script setup lang="ts">
import type { PreviewFile } from '../../index'
import { fetchPreviewFile, usePreviewLoader } from '../../loader'
import FilePreviewStatus from '../../status.vue'

defineOptions({ name: 'FilePreviewText' })

const props = defineProps<{ file: PreviewFile }>()

const { data: text, loading, error } = usePreviewLoader(async (signal) => (await fetchPreviewFile(props.file.url, signal)).text())
</script>

<template>
  <!-- 纯文本（txt、json、log、xml、yaml）按原文显示 -->
  <div class="relative h-full">
    <pre v-if="text !== undefined" class="m-0 h-full overflow-auto p-6 whitespace-pre-wrap break-all text-sm">{{ text }}</pre>
    <FilePreviewStatus :loading="loading" :error="error" />
  </div>
</template>
