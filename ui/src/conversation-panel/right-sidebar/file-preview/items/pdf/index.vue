<script setup lang="ts">
import { onBeforeUnmount, onMounted, useTemplateRef } from 'vue'
import type { PreviewFile } from '../../index'
import { useFileRequestHeaders } from '../../../../view/index'
import { createPdfRenderer } from '../../../knowledge-source/document-preview/index'
import FilePreviewStatus from '../../status.vue'

defineOptions({ name: 'FilePreviewPdf' })

const props = defineProps<{ file: PreviewFile }>()

const pdfRenderer = createPdfRenderer()
const getFileRequestHeaders = useFileRequestHeaders()
const { loading, error } = pdfRenderer
const scrollRef = useTemplateRef<HTMLElement>('scrollRef')
const pagesRef = useTemplateRef<HTMLElement>('pagesRef')

// 挂载后逐页绘制；滚动容器用于按可见区域绘制及宽度变化时重绘
onMounted(() => {
  if (pagesRef.value && scrollRef.value) void pdfRenderer.render(pagesRef.value, scrollRef.value, props.file.url, getFileRequestHeaders())
})
onBeforeUnmount(() => void pdfRenderer.destroy())
</script>

<template>
  <!-- PDF 用 pdf.js 逐页绘制为画布 -->
  <div class="relative h-full">
    <div ref="scrollRef" class="file-preview-pdf h-full overflow-auto">
      <div class="p-6">
        <div ref="pagesRef" class="file-preview-pages" :class="{ invisible: loading || error }" />
      </div>
    </div>
    <FilePreviewStatus :loading="loading" :error="error" />
  </div>
</template>

<style scoped lang="scss">
// 预留滚动条位置：内容超出出现滚动条时页面宽度不变，不触发重绘
.file-preview-pdf {
  scrollbar-gutter: stable;
}

.file-preview-pages :deep(canvas) {
  display: block;
  max-width: 100%;
  margin-bottom: 12px;
  &:last-child {
    margin-bottom: 0;
  }
}
</style>
