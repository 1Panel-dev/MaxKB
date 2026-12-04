<script setup lang="ts">
import type { PreviewFile } from '../../index'
import { fetchPreviewFile, usePreviewLoader } from '../../loader'
import FilePreviewStatus from '../../status.vue'

defineOptions({ name: 'FilePreviewHtml' })

const props = defineProps<{ file: PreviewFile }>()

const { data: html, loading, error } = usePreviewLoader(async (signal) => (await fetchPreviewFile(props.file.url, signal)).text())
</script>

<template>
  <!-- HTML 在沙箱 iframe 中渲染：允许脚本但与父页面隔离（无同源权限） -->
  <div class="relative h-full">
    <iframe v-if="html !== undefined" class="block size-full border-0" :srcdoc="html" sandbox="allow-scripts" />
    <FilePreviewStatus :loading="loading" :error="error" />
  </div>
</template>
