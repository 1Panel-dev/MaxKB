import type { ChatFile } from '@/api/types'
import { getFilePreviewType } from '../../../../right-sidebar/file-preview/index'
import { downloadChatFile } from '../../../../right-sidebar/file-preview/loader'
import { useRightSidebarStoreOptional } from '../../../../right-sidebar/index'
import { useFileRequestHeaders } from '../../../../view/index'

/**
 * 点击对话文件的打开方式，提问附件与回答文件共用：支持预览的格式在右侧栏预览，其余文件下载。
 * 工作流执行详情等无右侧栏的场景直接下载。
 */
export function useOpenChatFile() {
  const rightSidebar = useRightSidebarStoreOptional()
  const getFileRequestHeaders = useFileRequestHeaders()

  return (file: ChatFile) => {
    if (!file.url) return
    if (rightSidebar && getFilePreviewType(file.name)) rightSidebar.showFilePreview({ name: file.name, url: file.url })
    else void downloadChatFile(file.url, file.name, getFileRequestHeaders())
  }
}
