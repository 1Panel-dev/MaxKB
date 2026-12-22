/** 提供门户的智能体与历史对话接口。 */

import type { ResponsePage } from './core/types'
import type { ChatApplicationProfile, PortalApplicationCategory, PortalApplicationConversations } from '@/api/types'
import { get } from './core/request'

interface PortalApplicationPage extends ResponsePage<ChatApplicationProfile> {
  categories: PortalApplicationCategory[]
}

/** 分页获取门户可访问的智能体及分类，支持按名称和分类筛选。 */
const getPortalApplicationPage = (page: number, size: number, name?: string, categoryId?: string | null) => {
  return get<PortalApplicationPage>(`/v3/portal/application/${page}/${size}`, {
    name: name || undefined,
    category_id: categoryId || undefined,
  })
}

/** 分页获取门户可访问的智能体及各自最近的历史对话。 */
const getPortalConversationPage = (page: number, size: number) => {
  return get<ResponsePage<PortalApplicationConversations>>(`/v3/portal/chat/${page}/${size}`)
}

export default { getPortalApplicationPage, getPortalConversationPage }
