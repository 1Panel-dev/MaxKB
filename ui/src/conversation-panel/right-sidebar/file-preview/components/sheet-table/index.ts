import type { EChartsCoreOption } from 'echarts/core'
import type { CSSProperties } from 'vue'

/** 预览只展示每个工作表的前若干行列，完整内容需下载查看。 */
export const SPREADSHEET_PREVIEW_MAX_ROWS = 500
export const SPREADSHEET_PREVIEW_MAX_COLUMNS = 100

export interface SpreadsheetColumn {
  /** 列标题 A、B、C… */
  label: string
  /** 列宽（px），CSV 按内容自适应时不设置 */
  width?: number
}

/** 单元格：被合并单元格覆盖的格子不出现在行中。 */
export interface SpreadsheetCell {
  /** 所在列标题，作为渲染 key */
  key: string
  text: string
  colSpan?: number
  rowSpan?: number
  /** 填充、边框、字体，作用于表格单元格 */
  style?: CSSProperties
  /** 尺寸、对齐、换行，作用于单元格内容 */
  contentStyle?: CSSProperties
}

export interface SpreadsheetRow {
  /** 行号 */
  label: string
  /** 固定行高（px），未设置时随内容撑开 */
  height?: number
  cells: SpreadsheetCell[]
}

/** 浮动对象的锚点：所在的已渲染行、列序号（从 0 开始）及在该单元格内的偏移（px）。 */
export interface SpreadsheetAnchor {
  rowIndex: number
  columnIndex: number
  x: number
  y: number
}

/** 工作表上的浮动图表或图片。 */
export interface SpreadsheetDrawing {
  key: string
  from: SpreadsheetAnchor
  /** 双单元格锚点的终点，尺寸随行列变化；没有终点时使用 width / height */
  to?: SpreadsheetAnchor
  width: number
  height: number
  /** 图表的 ECharts 配置 */
  chart?: EChartsCoreOption
  /** 图表区背景与边框 */
  style?: CSSProperties
  /** 图片 data URL */
  image?: string
}

/** 预览用的工作表数据，单元格已转换为展示文本。 */
export interface SpreadsheetSheet {
  name: string
  columns: SpreadsheetColumn[]
  rows: SpreadsheetRow[]
  truncated: boolean
  /** xlsx 按原始列宽与单元格格式绘制；CSV 按内容自适应 */
  styled: boolean
  showGridLines: boolean
  drawings: SpreadsheetDrawing[]
}

/** 列序号（从 1 开始）转为 Excel 列名。 */
export function toColumnLabel(columnNumber: number): string {
  let label = ''
  for (let rest = columnNumber; rest > 0; rest = Math.floor((rest - 1) / 26)) {
    label = String.fromCharCode(65 + ((rest - 1) % 26)) + label
  }
  return label
}
