import type { FolderItem, FolderSource } from '@/api/types'
import { get } from '../../core/request'

/** 获取当前工作流所属工作空间的资源管理文件夹树。 */
const getFolderTree = (source: FolderSource, sourceId: string) => {
  return get<FolderItem[]>(`/system/resource/${source}/folder`, { source_id: sourceId })
}

export default { getFolderTree }
