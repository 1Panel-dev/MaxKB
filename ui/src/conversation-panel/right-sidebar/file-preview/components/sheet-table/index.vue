<script setup lang="ts">
import { computed, onBeforeUnmount, shallowRef, useTemplateRef, watch } from 'vue'
import { BarChart, LineChart, PieChart, ScatterChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TitleComponent, TooltipComponent } from 'echarts/components'
import { use } from 'echarts/core'
import { useI18n } from 'vue-i18n'
import type { SpreadsheetAnchor, SpreadsheetDrawing, SpreadsheetSheet } from './index'
import MkEchart from '@/components/mk-echart/index.vue'
import { SPREADSHEET_PREVIEW_MAX_COLUMNS, SPREADSHEET_PREVIEW_MAX_ROWS } from './index'

use([BarChart, LineChart, PieChart, ScatterChart, GridComponent, LegendComponent, TitleComponent, TooltipComponent])

defineOptions({ name: 'FilePreviewSheetTable' })

const props = defineProps<{ sheet: SpreadsheetSheet }>()

/** 行号列宽度（px） */
const ROW_HEADER_WIDTH = 40

const { t } = useI18n({ useScope: 'global' })
const truncatedMessage = t('chat.filePreview.truncatedMessage', {
  rows: SPREADSHEET_PREVIEW_MAX_ROWS,
  columns: SPREADSHEET_PREVIEW_MAX_COLUMNS,
})

// xlsx 按原始列宽固定布局，表格宽度为各列之和；CSV 按内容自适应
const tableWidth = computed(() =>
  props.sheet.styled ? `${props.sheet.columns.reduce((total, column) => total + (column.width ?? 0), ROW_HEADER_WIDTH)}px` : undefined,
)

interface DrawingBox {
  drawing: SpreadsheetDrawing
  left: number
  top: number
  width: number
  height: number
}

const tableRef = useTemplateRef<HTMLTableElement>('tableRef')
const drawingBoxes = shallowRef<DrawingBox[]>([])

// 锚点所在列的表头、所在行的位置（相对表格），加上格内偏移
function anchorPosition(table: HTMLTableElement, anchor: SpreadsheetAnchor) {
  const header = table.tHead?.rows[0]?.cells[anchor.columnIndex + 1]
  const row = table.tBodies[0]?.rows[anchor.rowIndex]
  return header && row ? { left: header.offsetLeft + anchor.x, top: row.offsetTop + anchor.y } : undefined
}

// 按渲染后的行列位置放置图表与图片：自动行高的行被换行文本撑高时随之移动
function layoutDrawings() {
  const table = tableRef.value
  if (!table || !props.sheet.drawings.length) {
    drawingBoxes.value = []
    return
  }
  drawingBoxes.value = props.sheet.drawings.flatMap((drawing) => {
    const from = anchorPosition(table, drawing.from)
    const to = drawing.to && anchorPosition(table, drawing.to)
    if (!from) return []
    const width = to ? to.left - from.left : drawing.width
    const height = to ? to.top - from.top : drawing.height
    return width > 0 && height > 0 ? [{ drawing, left: from.left, top: from.top, width, height }] : []
  })
}

let resizeObserver: ResizeObserver | undefined
watch(
  tableRef,
  (table) => {
    resizeObserver?.disconnect()
    if (!table) return
    // 首次观察时立即回调一次，完成初始布局
    resizeObserver = new ResizeObserver(layoutDrawings)
    resizeObserver.observe(table)
  },
  { flush: 'post' },
)
watch(() => props.sheet, layoutDrawings, { flush: 'post' })
onBeforeUnmount(() => resizeObserver?.disconnect())
</script>

<template>
  <!-- 单个工作表：列号、行号与单元格，xlsx 还原列宽、行高、合并单元格与单元格格式，超出部分提示下载查看 -->
  <el-empty v-if="!sheet.rows.length" :image-size="80" />
  <template v-else>
    <p v-if="sheet.truncated" class="mb-2 text-sm text-N600">{{ truncatedMessage }}</p>
    <div class="relative overflow-auto">
      <table
        ref="tableRef"
        class="spreadsheet-table"
        :class="{ 'is-styled': sheet.styled, 'is-gridless': !sheet.showGridLines }"
        :style="{ width: tableWidth }"
      >
        <colgroup v-if="sheet.styled">
          <col :style="{ width: `${ROW_HEADER_WIDTH}px` }" />
          <col v-for="column in sheet.columns" :key="column.label" :style="{ width: `${column.width}px` }" />
        </colgroup>
        <thead>
          <tr>
            <th />
            <th v-for="column in sheet.columns" :key="column.label">{{ column.label }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in sheet.rows" :key="row.label" :style="row.height ? { height: `${row.height}px` } : undefined">
            <th>{{ row.label }}</th>
            <td
              v-for="cell in row.cells"
              :key="cell.key"
              :colspan="cell.colSpan"
              :rowspan="cell.rowSpan"
              :style="cell.style"
              :title="cell.text || undefined"
            >
              <div v-if="sheet.styled" class="spreadsheet-cell" :style="cell.contentStyle">{{ cell.text }}</div>
              <template v-else>{{ cell.text }}</template>
            </td>
          </tr>
        </tbody>
      </table>
      <!-- 浮动图表与图片，叠放在锚定的单元格位置 -->
      <div
        v-for="box in drawingBoxes"
        :key="box.drawing.key"
        class="absolute overflow-hidden"
        :style="[{ left: `${box.left}px`, top: `${box.top}px`, width: `${box.width}px`, height: `${box.height}px` }, box.drawing.style]"
      >
        <MkEchart v-if="box.drawing.chart" :option="box.drawing.chart" width="100%" height="100%" />
        <img v-else :src="box.drawing.image" alt="" class="block size-full" />
      </div>
    </div>
  </template>
</template>

<style scoped lang="scss">
.spreadsheet-table {
  border-collapse: collapse;
  font-size: 12px;
  th,
  td {
    max-width: 240px;
    padding: 4px 8px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    border: 1px solid var(--el-border-color-lighter);
  }
  th {
    font-weight: normal;
    color: var(--el-text-color-secondary);
    background-color: var(--el-fill-color-light);
  }

  // xlsx：固定列宽；单元格内容自行裁剪，左对齐文本可溢出到右侧空白单元格
  &.is-styled {
    table-layout: fixed;
    font-size: 11pt;
    color: var(--el-text-color-primary);
    th {
      max-width: none;
      padding: 0 4px;
      font-size: 12px;
      text-align: center;
    }
    td {
      max-width: none;
      padding: 0;
      overflow: visible;
      vertical-align: top;
    }
  }
  // 工作表关闭了网格线时只绘制单元格自身的边框
  &.is-gridless td {
    border: none;
  }
}

.spreadsheet-cell {
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  padding: 0 3px;
  overflow: hidden;
  line-height: 1.3;
  word-break: break-word;
}
</style>
