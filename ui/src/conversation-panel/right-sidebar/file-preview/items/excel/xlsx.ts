import type {
  SpreadsheetAnchor,
  SpreadsheetCell,
  SpreadsheetColumn,
  SpreadsheetDrawing,
  SpreadsheetRow,
  SpreadsheetSheet,
} from '../../components/sheet-table/index'
import type { ChartDataSource, ChartRangeData } from './xlsx-chart'
import type { DrawingAnchorPoint, SheetDrawing } from './xlsx-drawing'
import type { Border, Cell, Fill, Font, Workbook, Worksheet } from 'exceljs'
import type { CSSProperties } from 'vue'
import { SPREADSHEET_PREVIEW_MAX_COLUMNS, SPREADSHEET_PREVIEW_MAX_ROWS, toColumnLabel } from '../../components/sheet-table/index'
import { toChartPreview } from './xlsx-chart'
import { DEFAULT_THEME_COLORS, parseThemeColors, resolveColor } from './xlsx-color'
import { readSheetDrawings } from './xlsx-drawing'

type ExcelJsModule = typeof import('exceljs')
type JSZipModule = typeof import('jszip')
type CellKind = 'text' | 'number' | 'boolean'

// exceljs 体积较大，首次预览时才加载；浏览器构建为 UMD，具名导出可能挂在 default 上
let excelJsLoader: Promise<ExcelJsModule> | undefined
function loadExcelJs() {
  excelJsLoader ??= import('exceljs').then((module) => ((module as ExcelJsModule & { default?: ExcelJsModule }).default ?? module) as ExcelJsModule)
  return excelJsLoader
}

// 读取主题、绘图部件时使用；与 docx-preview 共用同一份 jszip
let jsZipLoader: Promise<JSZipModule> | undefined
function loadJSZip() {
  jsZipLoader ??= import('jszip').then((module) => ((module as JSZipModule & { default?: JSZipModule }).default ?? module) as JSZipModule)
  return jsZipLoader
}

const DRAWING_PART_PATTERN = /^xl\/(drawings|charts)\//
const THEME_PART_PATTERN = /^xl\/theme\/theme\d*\.xml$/

interface PreparedWorkbook {
  data: ArrayBuffer
  themeColors: string[]
  drawings: Map<string, SheetDrawing[]>
}

/**
 * 读取主题色与各工作表的图表、图片，再把绘图部件交给 exceljs 前移除：
 * exceljs 不需要绘图，且 openpyxl 等工具生成的绘图 XML 不带 xdr: 前缀，exceljs 无法解析，会导致整个文件加载失败。
 */
async function prepareWorkbook(buffer: ArrayBuffer): Promise<PreparedWorkbook> {
  const JSZip = await loadJSZip()
  const zip = await JSZip.loadAsync(buffer)
  const themePart = zip.file(THEME_PART_PATTERN)[0]
  const themeColors = themePart ? parseThemeColors(await themePart.async('string')) : DEFAULT_THEME_COLORS
  const drawings = await readSheetDrawings(zip)
  const drawingParts = zip.file(DRAWING_PART_PATTERN)
  if (!drawingParts.length) return { data: buffer, themeColors, drawings }
  drawingParts.forEach((part) => zip.remove(part.name))
  return { data: await zip.generateAsync({ type: 'arraybuffer' }), themeColors, drawings }
}

// 去掉格式中的颜色、条件（[Red]、[>100]）、对齐占位（_x、*x）与转义符，引号内文字原样保留
function cleanFormatSection(section: string) {
  return section
    .replace(/\[[^\]]*\]/g, '')
    .replace(/[_*]./g, '')
    .replace(/"([^"]*)"|\\(.)/g, (_, quoted: string | undefined, escaped: string | undefined) => quoted ?? escaped ?? '')
}

// 未设置格式的数字去掉浮点误差，如 0.07200000000000001 显示为 0.072
function formatGeneralNumber(value: number) {
  return String(Number(value.toPrecision(15)))
}

/**
 * 按单元格数字格式显示数值：支持小数位、千分位、百分比及前后缀文字（如 0.00" 元"、#,##0.0、0.0%）；
 * 负数分段、分数、科学计数等复杂格式按常规数字显示。
 */
export function formatNumberCell(value: number, numFmt?: string): string {
  const section = cleanFormatSection((numFmt ?? '').split(';')[0] ?? '')
  const pattern = section.match(/[#0?][#0?,]*(\.[#0?]+)?/)
  if (!pattern || /E[+-]|\//i.test(section)) return formatGeneralNumber(value)
  const fraction = pattern[1] ?? ''
  const formatted = new Intl.NumberFormat('en-US', {
    minimumFractionDigits: (fraction.match(/0/g) ?? []).length,
    maximumFractionDigits: Math.max(fraction.length - 1, 0),
    useGrouping: pattern[0].includes(','),
  }).format(section.includes('%') ? value * 100 : value)
  return section.replace(pattern[0], formatted)
}

/** exceljs 按 UTC 还原日期；格式含时分秒时带上时间，纯时间格式只显示时间。 */
export function formatDateCell(value: Date, numFmt?: string): string {
  if (Number.isNaN(value.getTime())) return ''
  const [date, time] = value.toISOString().slice(0, 19).split('T') as [string, string]
  const section = cleanFormatSection(numFmt ?? '')
  const hasDate = /[yd]/i.test(section) || !section
  const hasTime = /[hs]/i.test(section)
  if (hasDate && hasTime) return `${date} ${time}`
  return hasTime ? time : date
}

// 数值与日期按格式显示（公式取缓存的计算结果），文本、富文本、超链接等使用 exceljs 的展示文本；kind 决定常规对齐方式
function readCell(cell: Cell): { text: string; kind: CellKind } {
  const value = cell.value
  const result = value !== null && typeof value === 'object' && 'result' in value ? value.result : value
  if (typeof result === 'number') return { text: formatNumberCell(result, cell.numFmt), kind: 'number' }
  if (result instanceof Date) return { text: formatDateCell(result, cell.numFmt), kind: 'number' }
  if (typeof result === 'boolean') return { text: result ? 'TRUE' : 'FALSE', kind: 'boolean' }
  return { text: cell.text ?? '', kind: result !== null && typeof result === 'object' && 'error' in result ? 'boolean' : 'text' }
}

// Excel 列宽以字符数计，按默认字体（最大数字宽 7px）换算；行高以磅计
const DEFAULT_COLUMN_WIDTH = 64
const POINT_TO_PIXEL = 4 / 3
const CELL_PADDING = 3
const INDENT_WIDTH = 9
/** 文本向右溢出到空白单元格时最多跨越的列数 */
const MAX_OVERFLOW_COLUMNS = 20

const toColumnWidth = (width: number | undefined) => (width ? Math.round(width * 7) : DEFAULT_COLUMN_WIDTH)

function toBorderCss(border: Partial<Border> | undefined, themeColors: string[]) {
  if (!border?.style) return undefined
  const color = resolveColor(border.color, themeColors) ?? '#000'
  const style = border.style
  if (style === 'double') return `3px double ${color}`
  if (style === 'thick') return `3px solid ${color}`
  const width = style.startsWith('medium') ? 2 : 1
  if (style === 'dotted' || style === 'hair') return `${width}px dotted ${color}`
  if (style.includes('ash') || style.includes('Dot')) return `${width}px dashed ${color}`
  return `${width}px solid ${color}`
}

function toFillColor(fill: Fill | undefined, themeColors: string[]) {
  if (!fill) return undefined
  if (fill.type === 'gradient') return resolveColor(fill.stops?.[0]?.color, themeColors)
  if (!fill.pattern || fill.pattern === 'none') return undefined
  return resolveColor(fill.fgColor, themeColors)
}

function toFontStyle(font: Partial<Font> | undefined, themeColors: string[]): CSSProperties {
  if (!font) return {}
  const decorations = [font.underline && font.underline !== 'none' ? 'underline' : '', font.strike ? 'line-through' : ''].filter(Boolean)
  return {
    color: resolveColor(font.color, themeColors),
    fontSize: font.size ? `${font.size}pt` : undefined,
    fontWeight: font.bold ? 'bold' : undefined,
    fontStyle: font.italic ? 'italic' : undefined,
    textDecoration: decorations.length ? decorations.join(' ') : undefined,
    textDecorationStyle: typeof font.underline === 'string' && font.underline.startsWith('double') ? 'double' : undefined,
  }
}

const TEXT_ALIGN: Readonly<Record<string, CSSProperties['textAlign']>> = {
  left: 'left',
  center: 'center',
  centerContinuous: 'center',
  right: 'right',
  justify: 'justify',
  distributed: 'justify',
  fill: 'left',
}
const DEFAULT_TEXT_ALIGN: Readonly<Record<CellKind, CSSProperties['textAlign']>> = { text: 'left', number: 'right', boolean: 'center' }
const VERTICAL_ALIGN: Readonly<Record<string, CSSProperties['justifyContent']>> = { top: 'flex-start', middle: 'center' }

interface MergeRange {
  top: number
  left: number
  bottom: number
  right: number
}

interface CellData {
  cell: Cell
  text: string
  kind: CellKind
}

// 从起始行 / 列及格内偏移开始，累加行高 / 列宽直到覆盖指定尺寸，返回最后覆盖到的序号（从 1 开始）
function lastCoveredIndex(start: number, offset: number, size: number, measure: (index: number) => number, limit: number) {
  let index = start
  let covered = measure(index) - offset
  while (covered < size && index < limit) covered += measure(++index)
  return index
}

/**
 * 把工作表转换为预览数据：按原始列宽、行高、合并单元格及字体、填充、边框、对齐绘制；
 * 隐藏的行列不显示，未设置换行的文本可溢出到右侧空白单元格。
 * 网格范围延伸到浮动图表、图片所在的行列，与 Excel 中一致。
 */
function toStyledSheet(worksheet: Worksheet, themeColors: string[], sheetDrawings: SheetDrawing[], source: ChartDataSource): SpreadsheetSheet {
  const truncated = worksheet.rowCount > SPREADSHEET_PREVIEW_MAX_ROWS || worksheet.columnCount > SPREADSHEET_PREVIEW_MAX_COLUMNS
  const defaultRowHeight = (worksheet.properties.defaultRowHeight || 15) * POINT_TO_PIXEL
  const measureColumn = (columnNumber: number) => {
    const column = worksheet.getColumn(columnNumber)
    return column.hidden ? 0 : toColumnWidth(column.width)
  }
  const measureRow = (rowNumber: number) => {
    const row = worksheet.findRow(rowNumber)
    return row?.hidden ? 0 : row?.height ? row.height * POINT_TO_PIXEL : defaultRowHeight
  }
  const drawingColumnEnd = Math.max(
    0,
    ...sheetDrawings.map(({ from, to, width }) =>
      to ? to.column + 1 : lastCoveredIndex(from.column + 1, from.x, width, measureColumn, SPREADSHEET_PREVIEW_MAX_COLUMNS),
    ),
  )
  const drawingRowEnd = Math.max(
    0,
    ...sheetDrawings.map(({ from, to, height }) =>
      to ? to.row + 1 : lastCoveredIndex(from.row + 1, from.y, height, measureRow, SPREADSHEET_PREVIEW_MAX_ROWS),
    ),
  )
  const rowLimit = Math.min(Math.max(worksheet.rowCount, drawingRowEnd), SPREADSHEET_PREVIEW_MAX_ROWS)
  const columnLimit = Math.min(Math.max(worksheet.columnCount, drawingColumnEnd), SPREADSHEET_PREVIEW_MAX_COLUMNS)
  const columnNumbers = Array.from({ length: columnLimit }, (_, index) => index + 1).filter(
    (columnNumber) => !worksheet.getColumn(columnNumber).hidden,
  )
  const rowNumbers = Array.from({ length: rowLimit }, (_, index) => index + 1).filter((rowNumber) => !worksheet.getRow(rowNumber).hidden)
  const columnWidths = new Map(columnNumbers.map((columnNumber) => [columnNumber, toColumnWidth(worksheet.getColumn(columnNumber).width)]))
  const rowHeights = new Map(
    rowNumbers.map((rowNumber) => {
      const height = worksheet.getRow(rowNumber).height
      return [rowNumber, { height: height ? height * POINT_TO_PIXEL : defaultRowHeight, fixed: Boolean(height) }]
    }),
  )

  // 读取单元格、合并区域与边框。边框按格线记录：某格的右边框与右侧格的左边框是同一条线，两侧单元格绘制时取同一值，避免折叠边框时互相覆盖
  const cells = new Map<string, CellData>()
  const merges = new Map<string, MergeRange>()
  const horizontalLines = new Map<string, string>()
  const verticalLines = new Map<string, string>()
  const setLine = (lines: Map<string, string>, key: string, border: Partial<Border> | undefined) => {
    const css = toBorderCss(border, themeColors)
    if (css) lines.set(key, css)
  }
  for (let rowNumber = 1; rowNumber <= rowLimit; rowNumber++) {
    const row = worksheet.getRow(rowNumber)
    for (let columnNumber = 1; columnNumber <= columnLimit; columnNumber++) {
      const cell = row.getCell(columnNumber)
      cells.set(`${rowNumber}:${columnNumber}`, { cell, ...readCell(cell) })
      if (cell.isMerged) {
        const master = cell.master
        const range = merges.get(master.address) ?? { top: Number(master.row), left: Number(master.col), bottom: rowNumber, right: columnNumber }
        range.bottom = Math.max(range.bottom, rowNumber)
        range.right = Math.max(range.right, columnNumber)
        merges.set(master.address, range)
      }
      const border = cell.border
      if (!border) continue
      setLine(horizontalLines, `${rowNumber}:${columnNumber}`, border.top)
      setLine(horizontalLines, `${rowNumber + 1}:${columnNumber}`, border.bottom)
      setLine(verticalLines, `${rowNumber}:${columnNumber}`, border.left)
      setLine(verticalLines, `${rowNumber}:${columnNumber + 1}`, border.right)
    }
  }
  const coveredCells = new Set<string>()
  merges.forEach((range, address) => {
    for (let rowNumber = range.top; rowNumber <= range.bottom; rowNumber++) {
      for (let columnNumber = range.left; columnNumber <= range.right; columnNumber++) {
        const key = `${rowNumber}:${columnNumber}`
        if (cells.get(key)?.cell.address !== address) coveredCells.add(key)
      }
    }
  })
  const firstLine = (lines: Map<string, string>, keys: string[]) => keys.map((key) => lines.get(key)).find(Boolean)
  const between = (from: number, to: number) => Array.from({ length: to - from + 1 }, (_, index) => from + index)

  const rows: SpreadsheetRow[] = rowNumbers.map((rowNumber) => {
    const rowCells: SpreadsheetCell[] = []
    columnNumbers.forEach((columnNumber, columnIndex) => {
      const key = `${rowNumber}:${columnNumber}`
      if (coveredCells.has(key)) return
      const { cell, text, kind } = cells.get(key)!
      const range = merges.get(cell.address) ?? { top: rowNumber, left: columnNumber, bottom: rowNumber, right: columnNumber }
      const spannedRows = rowNumbers.filter((number) => number >= range.top && number <= range.bottom)
      const spannedColumns = columnNumbers.filter((number) => number >= range.left && number <= range.right)
      const alignment = cell.alignment ?? {}
      const textAlign = (alignment.horizontal && TEXT_ALIGN[alignment.horizontal]) || DEFAULT_TEXT_ALIGN[kind]
      const indent = (alignment.indent ?? 0) * INDENT_WIDTH
      const wrap = Boolean(alignment.wrapText)
      const height = spannedRows.reduce((total, number) => total + rowHeights.get(number)!.height, 0)
      const fixedHeight = spannedRows.every((number) => rowHeights.get(number)!.fixed)
      let width = spannedColumns.reduce((total, number) => total + columnWidths.get(number)!, 0)
      // 左对齐且不换行的文本可延伸到右侧连续的空白单元格，遇到有内容或被合并的单元格为止
      if (kind === 'text' && text && !wrap && textAlign === 'left' && spannedColumns.length === 1) {
        for (const nextColumn of columnNumbers.slice(columnIndex + 1, columnIndex + 1 + MAX_OVERFLOW_COLUMNS)) {
          const nextKey = `${rowNumber}:${nextColumn}`
          if (cells.get(nextKey)?.text || merges.has(cells.get(nextKey)!.cell.address) || coveredCells.has(nextKey)) break
          width += columnWidths.get(nextColumn)!
        }
      }
      rowCells.push({
        key: toColumnLabel(columnNumber),
        text,
        colSpan: spannedColumns.length > 1 ? spannedColumns.length : undefined,
        rowSpan: spannedRows.length > 1 ? spannedRows.length : undefined,
        style: {
          backgroundColor: toFillColor(cell.fill, themeColors),
          borderTop: firstLine(
            horizontalLines,
            between(range.left, range.right).map((number) => `${range.top}:${number}`),
          ),
          borderBottom: firstLine(
            horizontalLines,
            between(range.left, range.right).map((number) => `${range.bottom + 1}:${number}`),
          ),
          borderLeft: firstLine(
            verticalLines,
            between(range.top, range.bottom).map((number) => `${number}:${range.left}`),
          ),
          borderRight: firstLine(
            verticalLines,
            between(range.top, range.bottom).map((number) => `${number}:${range.right + 1}`),
          ),
          ...toFontStyle(cell.font, themeColors),
        },
        contentStyle: {
          width: `${width}px`,
          [fixedHeight ? 'height' : 'minHeight']: `${height}px`,
          justifyContent: VERTICAL_ALIGN[alignment.vertical ?? ''] ?? 'flex-end',
          textAlign,
          whiteSpace: wrap ? 'pre-wrap' : 'pre',
          paddingLeft: textAlign === 'left' ? `${CELL_PADDING + indent}px` : undefined,
          paddingRight: textAlign === 'right' ? `${CELL_PADDING + indent}px` : undefined,
        },
      })
    })
    const rowHeight = rowHeights.get(rowNumber)!
    return { label: String(rowNumber), height: rowHeight.fixed ? rowHeight.height : undefined, cells: rowCells }
  })

  const columns: SpreadsheetColumn[] = columnNumbers.map((columnNumber) => ({
    label: toColumnLabel(columnNumber),
    width: columnWidths.get(columnNumber),
  }))

  // 锚点换算为已渲染的行列序号：锚定在隐藏行列上时移到其后第一个可见行列，格内偏移归零
  const toAnchor = (point: DrawingAnchorPoint): SpreadsheetAnchor | undefined => {
    const columnIndex = columnNumbers.findIndex((columnNumber) => columnNumber >= point.column + 1)
    const rowIndex = rowNumbers.findIndex((rowNumber) => rowNumber >= point.row + 1)
    if (columnIndex < 0 || rowIndex < 0) return undefined
    return {
      columnIndex,
      rowIndex,
      x: columnNumbers[columnIndex] === point.column + 1 ? point.x : 0,
      y: rowNumbers[rowIndex] === point.row + 1 ? point.y : 0,
    }
  }
  const drawings: SpreadsheetDrawing[] = sheetDrawings.flatMap((drawing, index): SpreadsheetDrawing[] => {
    const from = toAnchor(drawing.from)
    const to = drawing.to ? toAnchor(drawing.to) : undefined
    if (!from || (!to && (!drawing.width || !drawing.height))) return []
    const base = { key: String(index), from, to, width: drawing.width, height: drawing.height }
    if (drawing.image) return [{ ...base, image: drawing.image }]
    const preview = drawing.chart ? toChartPreview(drawing.chart, source, themeColors) : undefined
    return preview ? [{ ...base, chart: preview.option, style: preview.frameStyle }] : []
  })

  return {
    name: worksheet.name,
    columns,
    rows,
    truncated,
    styled: true,
    showGridLines: worksheet.views?.[0]?.showGridLines !== false,
    drawings,
  }
}

const RANGE_REFERENCE = /^(?:'((?:[^']|'')+)'|([^'!]+))!\$?([A-Z]{1,3})\$?(\d+)(?::\$?([A-Z]{1,3})\$?(\d+))?$/i
/** 单个图表引用最多读取的单元格数 */
const MAX_CHART_POINTS = 10000

const toColumnNumber = (label: string) => [...label.toUpperCase()].reduce((total, letter) => total * 26 + letter.charCodeAt(0) - 64, 0)

/** 图表按引用（如 '日线数据'!$A$5:$A$246）从工作簿单元格取数；名称、多区域、外部引用交给图表缓存处理。 */
function createChartDataSource(workbook: Workbook): ChartDataSource {
  return {
    readRange(reference) {
      const match = reference.match(RANGE_REFERENCE)
      if (!match) return undefined
      const worksheet = workbook.getWorksheet(match[1]?.replace(/''/g, "'") ?? match[2])
      if (!worksheet) return undefined
      const [left, right] = [toColumnNumber(match[3]!), toColumnNumber(match[5] ?? match[3]!)].sort((a, b) => a - b) as [number, number]
      const [top, bottom] = [Number(match[4]), Number(match[6] ?? match[4])].sort((a, b) => a - b) as [number, number]
      if ((bottom - top + 1) * (right - left + 1) > MAX_CHART_POINTS) return undefined
      const data: ChartRangeData = { texts: [], numbers: [] }
      for (let rowNumber = top; rowNumber <= bottom; rowNumber++) {
        for (let columnNumber = left; columnNumber <= right; columnNumber++) {
          const cell = worksheet.findCell(rowNumber, columnNumber)
          const value = cell?.value
          const result = value !== null && typeof value === 'object' && 'result' in value ? value.result : value
          data.texts.push(cell ? readCell(cell).text : '')
          data.numbers.push(typeof result === 'number' ? result : null)
          if (typeof result === 'number') data.format ??= cell?.numFmt
        }
      }
      return data
    },
    formatNumber: formatNumberCell,
  }
}

function toWorkbookSheets(workbook: Workbook, themeColors: string[], drawings: Map<string, SheetDrawing[]>): SpreadsheetSheet[] {
  const source = createChartDataSource(workbook)
  return workbook.worksheets
    .filter((worksheet) => worksheet.state === 'visible')
    .map((worksheet) => toStyledSheet(worksheet, themeColors, drawings.get(worksheet.name) ?? [], source))
}

/** 解析 xlsx：读取单元格展示文本与格式、浮动图表与图片，不执行公式与宏。 */
export async function loadXlsxSheets(buffer: ArrayBuffer): Promise<SpreadsheetSheet[]> {
  const [{ data, themeColors, drawings }, ExcelJS] = await Promise.all([prepareWorkbook(buffer), loadExcelJs()])
  const workbook = new ExcelJS.Workbook()
  // 绘图部件已移除，工作表中指向绘图的 <drawing> 节点一并忽略
  await workbook.xlsx.load(data, { ignoreNodes: ['drawing'] })
  return toWorkbookSheets(workbook, themeColors, drawings)
}
