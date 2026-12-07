import { computed, ref } from 'vue'
import { CODE_EXTENSIONS } from '@/constants/file-type'
import { getFileExtension } from '@/utils/icon'

/** 右侧可预览的文件类型，每种类型的实现在 items/ 下同名小写文件夹中。 */
export const FILE_PREVIEW_TYPE = {
  PDF: 'PDF',
  HTML: 'HTML',
  MARKDOWN: 'MARKDOWN',
  TEXT: 'TEXT',
  CODE: 'CODE',
  EXCEL: 'EXCEL',
  CSV: 'CSV',
  WORD: 'WORD',
  PPT: 'PPT',
} as const

export type FilePreviewType = (typeof FILE_PREVIEW_TYPE)[keyof typeof FILE_PREVIEW_TYPE]

/** 待预览的文件。 */
export interface PreviewFile {
  name: string
  url: string
}

const PREVIEW_TYPE_BY_EXTENSION: Readonly<Record<string, FilePreviewType>> = {
  PDF: FILE_PREVIEW_TYPE.PDF,
  HTML: FILE_PREVIEW_TYPE.HTML,
  HTM: FILE_PREVIEW_TYPE.HTML,
  MD: FILE_PREVIEW_TYPE.MARKDOWN,
  MARKDOWN: FILE_PREVIEW_TYPE.MARKDOWN,
  TXT: FILE_PREVIEW_TYPE.TEXT,
  JSON: FILE_PREVIEW_TYPE.TEXT,
  LOG: FILE_PREVIEW_TYPE.TEXT,
  XML: FILE_PREVIEW_TYPE.TEXT,
  YAML: FILE_PREVIEW_TYPE.TEXT,
  YML: FILE_PREVIEW_TYPE.TEXT,
  ...Object.fromEntries(CODE_EXTENSIONS.map((extension) => [extension, FILE_PREVIEW_TYPE.CODE])),
  // 旧版 xls 为二进制格式，exceljs 不支持，仍按下载处理
  XLSX: FILE_PREVIEW_TYPE.EXCEL,
  CSV: FILE_PREVIEW_TYPE.CSV,
  // 旧版 doc 为二进制格式，docx-preview 不支持，仍按下载处理
  DOCX: FILE_PREVIEW_TYPE.WORD,
  // 旧版 ppt 为二进制格式，pptx-renderer 不支持，仍按下载处理
  PPTX: FILE_PREVIEW_TYPE.PPT,
}

/** 按扩展名判断预览方式，不支持预览时返回 null。 */
export function getFilePreviewType(fileName: string): FilePreviewType | null {
  return PREVIEW_TYPE_BY_EXTENSION[getFileExtension(fileName)] ?? null
}

/**
 * 文件预览面板 store：当前预览的文件。
 * 由右侧栏 store 创建并组合，右侧开合与面板切换由右侧栏 store 维护。
 */
export function createFilePreviewStore() {
  const previewFile = ref<PreviewFile | null>(null)
  const previewType = computed(() => (previewFile.value ? getFilePreviewType(previewFile.value.name) : null))

  const setPreviewFile = (file: PreviewFile) => {
    previewFile.value = file
  }

  return { previewFile, previewType, setPreviewFile }
}

export type FilePreviewStore = ReturnType<typeof createFilePreviewStore>
