<script setup lang="ts">
import { ref, watch } from 'vue'
import type { PreviewFile } from '../../index'
import SheetTable from '../../components/sheet-table/index.vue'
import { fetchPreviewFile, usePreviewLoader } from '../../loader'
import FilePreviewStatus from '../../status.vue'

defineOptions({ name: 'FilePreviewExcel' })

const props = defineProps<{ file: PreviewFile }>()

const {
  data: sheets,
  loading,
  error,
} = usePreviewLoader(async (signal) => {
  // xlsx 解析模块（exceljs、图表）首次预览时才加载
  const [response, { loadXlsxSheets }] = await Promise.all([fetchPreviewFile(props.file.url, signal), import('./xlsx')])
  return loadXlsxSheets(await response.arrayBuffer())
})
const activeSheet = ref('')
watch(sheets, (sheetList) => (activeSheet.value = sheetList?.[0]?.name ?? ''))
</script>

<template>
  <!-- Excel：还原单元格格式、图表与图片，多个工作表时按页签切换 -->
  <div class="relative h-full">
    <div v-if="sheets" class="h-full overflow-auto p-6">
      <el-empty v-if="!sheets.length" :image-size="80" />
      <SheetTable v-else-if="sheets.length === 1" :sheet="sheets[0]!" />
      <el-tabs v-else v-model="activeSheet">
        <el-tab-pane v-for="sheet in sheets" :key="sheet.name" :label="sheet.name" :name="sheet.name" lazy>
          <SheetTable :sheet="sheet" />
        </el-tab-pane>
      </el-tabs>
    </div>
    <FilePreviewStatus :loading="loading" :error="error" />
  </div>
</template>
