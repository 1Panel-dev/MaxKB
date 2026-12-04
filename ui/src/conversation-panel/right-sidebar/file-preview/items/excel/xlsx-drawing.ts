import type JSZip from 'jszip'

/** 绘图锚点：Excel 中从 0 开始的列、行号及格内偏移（px）。 */
export interface DrawingAnchorPoint {
  column: number
  row: number
  x: number
  y: number
}

/** 从 xlsx 包中读取的浮动对象，图表保留原始 XML，转换时再按单元格取数。 */
export interface SheetDrawing {
  from: DrawingAnchorPoint
  to?: DrawingAnchorPoint
  width: number
  height: number
  chart?: Document
  image?: string
}

const RELATIONSHIP_NAMESPACE = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
const EMU_PER_PIXEL = 9525
/** 单张图片上限，超出时不显示，避免 data URL 占用过多内存 */
const MAX_IMAGE_SIZE = 10 * 1024 * 1024
const IMAGE_MIME_TYPES: Readonly<Record<string, string>> = {
  png: 'image/png',
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  gif: 'image/gif',
  bmp: 'image/bmp',
  webp: 'image/webp',
  svg: 'image/svg+xml',
}

interface Relationship {
  type: string
  path: string
}

export const parseXml = (xml: string) => new DOMParser().parseFromString(xml, 'application/xml')

/** 按本地名查找直接子元素，兼容带前缀（xdr:、c:）与不带前缀的写法。 */
export function childElement(element: Element | null | undefined, name: string) {
  return element ? Array.from(element.children).find((child) => child.localName === name) : undefined
}

export function childElements(element: Element | null | undefined, name: string) {
  return element ? Array.from(element.children).filter((child) => child.localName === name) : []
}

export function descendantElement(element: Element | Document | null | undefined, name: string) {
  return element?.getElementsByTagNameNS('*', name)[0]
}

const toPixels = (emu: string | null | undefined) => Math.round(Number(emu ?? 0) / EMU_PER_PIXEL) || 0

// 关系目标为绝对路径（/xl/...）或相对当前部件的路径（../drawings/...）
function resolvePartPath(sourcePath: string, target: string) {
  if (target.startsWith('/')) return target.slice(1)
  const segments = sourcePath.split('/').slice(0, -1)
  target.split('/').forEach((segment) => {
    if (segment === '..') segments.pop()
    else if (segment && segment !== '.') segments.push(segment)
  })
  return segments.join('/')
}

async function readXml(zip: JSZip, path: string) {
  const file = zip.file(path)
  return file ? parseXml(await file.async('string')) : undefined
}

async function readRelationships(zip: JSZip, partPath: string): Promise<Map<string, Relationship>> {
  const slash = partPath.lastIndexOf('/')
  const document = await readXml(zip, `${partPath.slice(0, slash + 1)}_rels/${partPath.slice(slash + 1)}.rels`)
  if (!document) return new Map()
  return new Map(
    Array.from(document.getElementsByTagNameNS('*', 'Relationship'), (relationship) => [
      relationship.getAttribute('Id') ?? '',
      {
        type: relationship.getAttribute('Type') ?? '',
        path: relationship.getAttribute('TargetMode') === 'External' ? '' : resolvePartPath(partPath, relationship.getAttribute('Target') ?? ''),
      },
    ]),
  )
}

function readAnchorPoint(element: Element | undefined): DrawingAnchorPoint | undefined {
  if (!element) return undefined
  const value = (name: string) => childElement(element, name)?.textContent
  return { column: Number(value('col') ?? 0), row: Number(value('row') ?? 0), x: toPixels(value('colOff')), y: toPixels(value('rowOff')) }
}

async function readImage(zip: JSZip, path: string) {
  const mimeType = IMAGE_MIME_TYPES[path.split('.').pop()?.toLowerCase() ?? '']
  const file = zip.file(path)
  if (!mimeType || !file) return undefined
  const data = await file.async('base64')
  return data.length * 0.75 > MAX_IMAGE_SIZE ? undefined : `data:${mimeType};base64,${data}`
}

/** 读取一个绘图部件中的图表与图片；形状、文本框、组合对象不显示。 */
async function readDrawing(zip: JSZip, drawingPath: string): Promise<SheetDrawing[]> {
  const document = await readXml(zip, drawingPath)
  if (!document?.documentElement) return []
  const relationships = await readRelationships(zip, drawingPath)
  const drawings: SheetDrawing[] = []
  for (const anchor of Array.from(document.documentElement.children)) {
    const extent = childElement(anchor, 'ext')
    let from = readAnchorPoint(childElement(anchor, 'from'))
    const to = anchor.localName === 'twoCellAnchor' ? readAnchorPoint(childElement(anchor, 'to')) : undefined
    if (anchor.localName === 'absoluteAnchor') {
      const position = childElement(anchor, 'pos')
      from = { column: 0, row: 0, x: toPixels(position?.getAttribute('x')), y: toPixels(position?.getAttribute('y')) }
    }
    if (!from) continue
    const size = { width: toPixels(extent?.getAttribute('cx')), height: toPixels(extent?.getAttribute('cy')) }
    const chartId = childElement(anchor, 'graphicFrame') && descendantElement(anchor, 'chart')?.getAttributeNS(RELATIONSHIP_NAMESPACE, 'id')
    const imageId = childElement(anchor, 'pic') && descendantElement(anchor, 'blip')?.getAttributeNS(RELATIONSHIP_NAMESPACE, 'embed')
    const chartPath = chartId ? relationships.get(chartId)?.path : undefined
    const imagePath = imageId ? relationships.get(imageId)?.path : undefined
    if (chartPath) {
      const chart = await readXml(zip, chartPath)
      if (chart) drawings.push({ from, to, ...size, chart })
    } else if (imagePath) {
      const image = await readImage(zip, imagePath)
      if (image) drawings.push({ from, to, ...size, image })
    }
  }
  return drawings
}

/** 按工作表名读取各工作表的浮动图表与图片：工作簿 → 工作表 → 绘图部件 → 图表 / 图片。 */
export async function readSheetDrawings(zip: JSZip): Promise<Map<string, SheetDrawing[]>> {
  const result = new Map<string, SheetDrawing[]>()
  const rootRelationships = await readRelationships(zip, '')
  const workbookPath =
    [...rootRelationships.values()].find((relationship) => relationship.type.endsWith('/officeDocument'))?.path || 'xl/workbook.xml'
  const workbook = await readXml(zip, workbookPath)
  if (!workbook) return result
  const workbookRelationships = await readRelationships(zip, workbookPath)
  for (const sheet of Array.from(workbook.getElementsByTagNameNS('*', 'sheet'))) {
    const sheetPath = workbookRelationships.get(sheet.getAttributeNS(RELATIONSHIP_NAMESPACE, 'id') ?? '')?.path
    if (!sheetPath) continue
    const sheetRelationships = await readRelationships(zip, sheetPath)
    const drawingPath = [...sheetRelationships.values()].find((relationship) => relationship.type.endsWith('/drawing'))?.path
    if (!drawingPath) continue
    const drawings = await readDrawing(zip, drawingPath)
    if (drawings.length) result.set(sheet.getAttribute('name') ?? '', drawings)
  }
  return result
}
