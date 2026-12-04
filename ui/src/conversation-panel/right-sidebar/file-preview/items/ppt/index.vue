<script setup lang="ts">
import { onBeforeUnmount, onMounted, useTemplateRef } from 'vue'
import type { PreviewFile } from '../../index'
import { useFileRequestHeaders } from '../../../../view/index'
import FilePreviewStatus from '../../status.vue'
import { createPptRenderer } from './ppt'

defineOptions({ name: 'FilePreviewPpt' })

const props = defineProps<{ file: PreviewFile }>()

const pptRenderer = createPptRenderer()
const getFileRequestHeaders = useFileRequestHeaders()
const { loading, error } = pptRenderer
const scrollRef = useTemplateRef<HTMLElement>('scrollRef')
const slidesRef = useTemplateRef<HTMLElement>('slidesRef')

// 挂载后按幻灯片列表绘制；滚动容器用于按可见区域挂载幻灯片
onMounted(() => {
  if (slidesRef.value && scrollRef.value) void pptRenderer.render(slidesRef.value, scrollRef.value, props.file.url, getFileRequestHeaders())
})
onBeforeUnmount(() => pptRenderer.destroy())
</script>

<template>
  <!-- PPT 按幻灯片列表绘制，宽度随面板自适应 -->
  <div class="relative h-full">
    <div ref="scrollRef" class="h-full overflow-auto">
      <div class="p-6">
        <div ref="slidesRef" :class="{ invisible: loading || error }" />
      </div>
    </div>
    <FilePreviewStatus :loading="loading" :error="error" />
  </div>
</template>
