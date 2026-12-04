<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import type { PreviewFile } from '../../index'
import { fetchPreviewFile, usePreviewLoader } from '../../loader'
import FilePreviewStatus from '../../status.vue'
import { WORD_PREVIEW_SRCDOC, fitWordPages, renderWordDocument } from './word'

defineOptions({ name: 'FilePreviewWord' })

const props = defineProps<{ file: PreviewFile }>()

const {
  data: wordDocument,
  loading,
  error,
  fail,
  signal,
} = usePreviewLoader(async (signal) => (await fetchPreviewFile(props.file.url, signal)).arrayBuffer())
// 下载完成后 iframe 加载并绘制，绘制期间保持加载状态
const rendering = ref(true)
// 页面随 iframe 宽度缩放（面板拖拽、全屏切换时重新计算）
let resizeObserver: ResizeObserver | undefined

// iframe 加载完成后把文档绘制进去
async function renderWord(event: Event) {
  const frame = event.target as HTMLIFrameElement
  const target = frame.contentDocument
  if (!wordDocument.value || !target) return
  try {
    await renderWordDocument(target, wordDocument.value)
    if (signal.aborted) return
    // 首次观察时立即回调一次，完成初始缩放
    resizeObserver = new ResizeObserver(() => fitWordPages(target))
    resizeObserver.observe(frame)
  } catch {
    fail()
  } finally {
    rendering.value = false
  }
}

onBeforeUnmount(() => resizeObserver?.disconnect())
</script>

<template>
  <!-- Word 绘制到不允许脚本的同源沙箱 iframe，样式与链接均与父页面隔离 -->
  <div class="relative h-full">
    <iframe
      v-if="wordDocument"
      class="block size-full border-0"
      :class="{ invisible: rendering }"
      :srcdoc="WORD_PREVIEW_SRCDOC"
      sandbox="allow-same-origin"
      @load="renderWord"
    />
    <FilePreviewStatus :loading="loading || (Boolean(wordDocument) && rendering)" :error="error" />
  </div>
</template>
