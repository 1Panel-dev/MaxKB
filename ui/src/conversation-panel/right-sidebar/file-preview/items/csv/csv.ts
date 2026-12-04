import type { SpreadsheetSheet } from '../../components/sheet-table/index'
import { SPREADSHEET_PREVIEW_MAX_COLUMNS, SPREADSHEET_PREVIEW_MAX_ROWS, toColumnLabel } from '../../components/sheet-table/index'

// Excel 导出的 CSV 常为 GBK 编码：UTF-8 解码失败时按 GBK 解码；UTF-8 BOM 由解码器去除
function decodeCsv(buffer: ArrayBuffer) {
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(buffer)
  } catch {
    return new TextDecoder('gbk').decode(buffer)
  }
}

/**
 * 按 RFC 4180 解析 CSV：逗号分隔，双引号包裹的字段可含逗号、换行，"" 表示一个引号；兼容 CRLF / LF / CR 换行。
 * 读到 maxRows 行后停止，truncated 表示后面还有数据。
 */
export function parseCsv(text: string, maxRows: number): { rows: string[][]; truncated: boolean } {
  const rows: string[][] = []
  let row: string[] = []
  let field = ''
  let inQuotes = false
  let index = 0

  const endRow = () => {
    row.push(field)
    rows.push(row)
    row = []
    field = ''
  }

  while (index < text.length) {
    const char = text[index]
    if (inQuotes) {
      if (char === '"' && text[index + 1] === '"') {
        field += '"'
        index += 2
        continue
      }
      if (char === '"') inQuotes = false
      else field += char
      index++
      continue
    }
    if (char === '"' && field === '') {
      inQuotes = true
    } else if (char === ',') {
      row.push(field)
      field = ''
    } else if (char === '\r' || char === '\n') {
      if (rows.length === maxRows) return { rows, truncated: true }
      endRow()
      if (char === '\r' && text[index + 1] === '\n') index++
    } else {
      field += char
    }
    index++
  }
  // 末尾没有换行时补上最后一行；以换行结尾不产生空行
  if (field !== '' || row.length > 0) {
    if (rows.length === maxRows) return { rows, truncated: true }
    endRow()
  }
  return { rows, truncated: false }
}

/** CSV 作为单个工作表，不带单元格格式。 */
export function loadCsvSheet(name: string, buffer: ArrayBuffer): SpreadsheetSheet {
  const text = decodeCsv(buffer)
  const { rows, truncated } = parseCsv(text, SPREADSHEET_PREVIEW_MAX_ROWS)
  const totalColumns = rows.reduce((max, row) => Math.max(max, row.length), 0)
  const columnCount = Math.min(totalColumns, SPREADSHEET_PREVIEW_MAX_COLUMNS)
  const columns = Array.from({ length: columnCount }, (_, index) => ({ label: toColumnLabel(index + 1) }))
  return {
    name,
    columns,
    rows: rows.map((row, rowIndex) => ({
      label: String(rowIndex + 1),
      cells: columns.map((column, index) => ({ key: column.label, text: row[index] ?? '' })),
    })),
    truncated: truncated || totalColumns > SPREADSHEET_PREVIEW_MAX_COLUMNS,
    styled: false,
    showGridLines: true,
    drawings: [],
  }
}
