/** 提供跨页面复用的文件后缀识别、类型校验和图标匹配函数。 */

import type { KnowledgeType } from '@/api/types'
import fileImageIcon from '@/assets/file-type/file-image-icon.svg'
import webLinkIcon from '@/assets/file-type/web-link-icon.svg'
import {
  AUDIO_EXTENSIONS,
  CODE_EXTENSIONS,
  CODE_LANGUAGES_WITH_ICON,
  CODE_LANGUAGE_BY_EXTENSION,
  DOCUMENT_EXTENSIONS,
  IMAGE_EXTENSIONS,
  VIDEO_EXTENSIONS,
} from '@/constants/file-type'
import { KNOWLEDGE_TYPE_KEY, KNOWLEDGE_TYPE_MAP } from '@/constants/knowledge'

/** 获取文件名中不含点号的大写后缀；无有效后缀时返回空字符串。 */
export function getFileExtension(fileName: string): string {
  const baseName = fileName.split(/[\\/]/).pop() ?? ''
  const separatorIndex = baseName.lastIndexOf('.')

  if (separatorIndex <= 0 || separatorIndex === baseName.length - 1) return ''
  return baseName.slice(separatorIndex + 1).toUpperCase()
}

/** 判断文件是否为图片。 */
export function isImage(fileName: string): boolean {
  return IMAGE_EXTENSIONS.includes(getFileExtension(fileName))
}

/** 判断文件是否为文档。 */
export function isDocument(fileName: string): boolean {
  return DOCUMENT_EXTENSIONS.includes(getFileExtension(fileName))
}

/** 判断文件是否为音频。 */
export function isAudio(fileName: string): boolean {
  return AUDIO_EXTENSIONS.includes(getFileExtension(fileName))
}

/** 判断文件是否为视频。 */
export function isVideo(fileName: string): boolean {
  return VIDEO_EXTENSIONS.includes(getFileExtension(fileName))
}

/** 返回文件图标 URL；图片标记优先于 Web 知识库类型，未传时按后缀匹配。 */
export function getFileIconUrl(fileName: string, knowledgeType?: KnowledgeType | null, isImageType?: boolean): string {
  if (isImageType) return fileImageIcon
  if (knowledgeType != null && KNOWLEDGE_TYPE_MAP[knowledgeType] === KNOWLEDGE_TYPE_KEY.WEB) return webLinkIcon

  const extension = getFileExtension(fileName)
  let iconName = 'unknown'

  if (isDocument(fileName) || extension === 'DOC' || extension === 'ZIP') {
    // 保留历史文件图标支持，不扩展消息附件的文档类型白名单。
    iconName = extension.toLowerCase()
  } else if (extension === 'PPT' || extension === 'PPTX') {
    iconName = 'pptx'
  } else if (CODE_EXTENSIONS.includes(extension)) {
    // 常用语言用专属图标，其余代码文件用通用代码图标
    const language = CODE_LANGUAGE_BY_EXTENSION[extension]
    iconName = language && CODE_LANGUAGES_WITH_ICON.includes(language) ? `code-${language}` : 'code'
  } else if (isAudio(fileName)) {
    iconName = 'file-audio'
  } else if (isVideo(fileName)) {
    iconName = 'file-video'
  }

  return new URL(`../assets/file-type/${iconName}-icon.svg`, import.meta.url).href
}

/*
  icon url
*/
export const resetUrl = (url?: string | null, useDefault?: boolean) => {
  const sourceUrl = url || (useDefault ? './favicon.ico' : '')
  if (sourceUrl && sourceUrl.startsWith('./')) {
    return `${window.MaxKB?.prefix}/${sourceUrl.substring(2)}`
  }
  return sourceUrl
}
