<script setup lang="ts">
import { computed } from 'vue'
import type { PreviewFile } from '../../index'
import { usePreviewLoader } from '../../loader'
import FilePreviewStatus from '../../status.vue'
import { CODE_LANGUAGE_BY_EXTENSION } from '@/constants/file-type'
import { getFileExtension } from '@/utils/icon'

defineOptions({ name: 'FilePreviewCode' })

const props = defineProps<{ file: PreviewFile }>()

const { data: code, loading, error } = usePreviewLoader(async (fetchFile) => (await fetchFile(props.file.url)).text())

/** 包成 Markdown 代码块交给 MdPreview 高亮；围栏比代码中最长的连续反引号多一位，避免提前闭合。 */
const codeMarkdown = computed(() => {
  if (code.value === undefined) return undefined
  const language = CODE_LANGUAGE_BY_EXTENSION[getFileExtension(props.file.name)] ?? ''
  const longestBackticks = Math.max(0, ...(code.value.match(/`+/g) ?? []).map((backticks) => backticks.length))
  const fence = '`'.repeat(Math.max(3, longestBackticks + 1))
  return `${fence}${language}\n${code.value.replace(/\n$/, '')}\n${fence}`
})
</script>

<template>
  <!-- 源代码按语言高亮显示，带行号 -->
  <div class="file-preview-code relative h-full">
    <div v-if="codeMarkdown !== undefined" class="h-full overflow-auto">
      <MdPreview class="p-6" :model-value="codeMarkdown" show-code-row-number no-img-zoom-in />
    </div>
    <FilePreviewStatus :loading="loading" :error="error" />
  </div>
</template>

<style scoped lang="scss">
// Markdown 清洗会去掉 md-editor 行号依赖的 rn-wrapper 属性，这里按保留下来的 data-line-number 只为代码预览补行号样式
.file-preview-code :deep(.md-editor-preview .md-editor-code pre code .md-editor-code-line.md-editor-code-line-numbered) {
  grid-template-columns: var(--md-code-line-number-width) minmax(0, 1fr);
}

.file-preview-code :deep(.md-editor-code-line-numbered > [data-line-number]) {
  display: inline-flex;
  justify-content: flex-end;
  color: var(--md-theme-code-line-number-color);
  pointer-events: none;
  user-select: none;

  &::before {
    content: attr(data-line-number);
  }
}
</style>
