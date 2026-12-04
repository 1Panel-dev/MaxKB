<script setup lang="ts">
import type { PreviewFile } from '../../index'
import SheetTable from '../../components/sheet-table/index.vue'
import { fetchPreviewFile, usePreviewLoader } from '../../loader'
import FilePreviewStatus from '../../status.vue'
import { loadCsvSheet } from './csv'

defineOptions({ name: 'FilePreviewCsv' })

const props = defineProps<{ file: PreviewFile }>()

const {
  data: sheet,
  loading,
  error,
} = usePreviewLoader(async (signal) => loadCsvSheet(props.file.name, await (await fetchPreviewFile(props.file.url, signal)).arrayBuffer()))
</script>

<template>
  <!-- CSV：按内容自适应列宽的单个表格，兼容 GBK 编码 -->
  <div class="relative h-full">
    <div v-if="sheet" class="h-full overflow-auto p-6">
      <SheetTable :sheet="sheet" />
    </div>
    <FilePreviewStatus :loading="loading" :error="error" />
  </div>
</template>
